"""
iCloud-kalender (og andre CalDAV-kalendere) til Aula-kalenderagenten.

Taler CalDAV direkte med httpx, icalendar og Pythons egne XML- og mail-moduler, så der
ikke skal installeres noget nyt (vigtigt på Windows, hvor nye programfiler kan blive
blokeret). Bruges, når "calendar_provider" i config.json er "icloud" eller "caldav".

Klassen har de samme metoder som Outlook-klassen (Graph) i agent.py, og aftalerne kommer
ind og ud i samme form, så resten af agenten ikke kan se forskel:
    calendar_id, list_events, create_event, update_event, delete_event, send_mail, username

Login sker med en app-specifik adgangskode (iCloud: account.apple.com > Log ind og
sikkerhed > App-specifikke adgangskoder). Den samme adgangskode bruges til at sende
ugemailen gennem iCloud Mail (SMTP).
"""
from __future__ import annotations

import smtplib
import ssl
import uuid
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import httpx

ICLOUD_CALDAV_URL = "https://caldav.icloud.com/"
ICLOUD_SMTP_HOST = "smtp.mail.me.com"
ICLOUD_SMTP_PORT = 587
ICLOUD_MAIL_DOMAINS = ("icloud.com", "me.com", "mac.com")
PRODID = "-//Aula-kalenderagent//DA"
MARKER = "X-AULA-AGENT"

NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav", "cs": "http://calendarserver.org/ns/",
      "ical": "http://apple.com/ns/ical/"}
for _prefix, _uri in NS.items():
    ET.register_namespace(_prefix, _uri)

_PROPFIND_PRINCIPAL = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:"><d:prop><d:current-user-principal/></d:prop></d:propfind>"""
_PROPFIND_HOME = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
<d:prop><c:calendar-home-set/></d:prop></d:propfind>"""
_PROPFIND_CALENDARS = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
<d:prop><d:displayname/><d:resourcetype/><c:supported-calendar-component-set/></d:prop></d:propfind>"""


def is_icloud_mail(address: str) -> bool:
    return address.strip().lower().rsplit("@", 1)[-1] in ICLOUD_MAIL_DOMAINS


def norm_url(url: str) -> str:
    """Samme adresse skrevet ens: ingen standardport, procent-kodning fjernet i stien."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port
    if port and not ((parts.scheme == "https" and port == 443) or (parts.scheme == "http" and port == 80)):
        host = f"{host}:{port}"
    return urlunsplit((parts.scheme, host, unquote(parts.path), "", ""))


def _quoted(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, quote(unquote(parts.path), safe="/@:+,;=-._~"), parts.query, ""))


class CalDavError(RuntimeError):
    pass


class CalDavCalendar:
    """En CalDAV-kalender med samme metoder som Outlook-klassen i agent.py."""

    def __init__(self, url: str, username: str, password: str, tz: ZoneInfo,
                 login_error: type[Exception] = PermissionError, mail: "SmtpMail | None" = None,
                 transport: httpx.BaseTransport | None = None, timeout: float = 60):
        self.start_url = url if url.endswith("/") else url + "/"
        self.username = username
        self.tz = tz
        self.login_error = login_error
        self.mail = mail
        self.http = httpx.Client(auth=(username, password), timeout=timeout, transport=transport,
                                 headers={"User-Agent": "Aula-kalenderagent"})
        self._home: str | None = None

    # HTTP ---------------------------------------------------------------- #
    def _request(self, method: str, url: str, body: str | bytes | None = None, headers: dict | None = None,
                 ok: tuple[int, ...] = (200, 201, 204, 207)) -> httpx.Response:
        """Følger omdirigeringer selv, så login sendes med, også når iCloud flytter til en anden server."""
        hdrs = dict(headers or {})
        if isinstance(body, str):
            body = body.encode("utf-8")
            hdrs.setdefault("Content-Type", "application/xml; charset=utf-8")
        for _ in range(6):
            r = self.http.request(method, _quoted(url), content=body, headers=hdrs)
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                continue
            if r.status_code == 401:
                raise self.login_error(
                    "Kalenderen afviste login. Den app-specifikke adgangskode er forkert eller trukket tilbage.")
            if r.status_code not in ok:
                raise CalDavError(f"CalDAV {method} {url}: {r.status_code} {r.text[:300]}")
            r.final_url = url  # type: ignore[attr-defined]
            return r
        raise CalDavError(f"CalDAV {method} {url}: for mange omdirigeringer")

    def _propfind(self, url: str, body: str, depth: str) -> tuple[str, ET.Element]:
        r = self._request("PROPFIND", url, body, {"Depth": depth})
        return r.final_url, ET.fromstring(r.content)  # type: ignore[attr-defined]

    @staticmethod
    def _href(elem: ET.Element | None) -> str | None:
        if elem is None:
            return None
        h = elem.find("d:href", NS)
        return h.text.strip() if h is not None and h.text else None

    # Opdagelse ----------------------------------------------------------- #
    def home(self) -> str:
        """Kalender-hjemmet (fx https://p42-caldav.icloud.com/123/calendars/)."""
        if self._home:
            return self._home
        base, tree = self._propfind(self.start_url, _PROPFIND_PRINCIPAL, "0")
        principal = self._href(tree.find(".//d:current-user-principal", NS))
        if not principal:
            raise CalDavError("Kalenderen oplyste ikke, hvem du er logget ind som (current-user-principal).")
        principal_url = urljoin(base, principal)
        base, tree = self._propfind(principal_url, _PROPFIND_HOME, "0")
        home = self._href(tree.find(".//c:calendar-home-set", NS))
        if not home:
            raise CalDavError("Kalenderen oplyste ikke, hvor dine kalendere ligger (calendar-home-set).")
        home_url = urljoin(base, home)
        self._home = home_url if home_url.endswith("/") else home_url + "/"
        return self._home

    def calendars(self) -> list[tuple[str, str]]:
        """(navn, adresse) for kalendere, der kan indeholde aftaler."""
        base, tree = self._propfind(self.home(), _PROPFIND_CALENDARS, "1")
        out = []
        for resp in tree.findall("d:response", NS):
            href = self._href(resp)
            if not href:
                continue
            prop = resp.find(".//d:prop", NS)
            if prop is None or prop.find("d:resourcetype/c:calendar", NS) is None:
                continue
            comps = prop.find("c:supported-calendar-component-set", NS)
            if comps is not None and len(comps):
                names = {c.get("name", "").upper() for c in comps}
                if "VEVENT" not in names:
                    continue  # fx påmindelser (VTODO)
            name_el = prop.find("d:displayname", NS)
            name = (name_el.text or "").strip() if name_el is not None else ""
            out.append((name, norm_url(urljoin(base, href))))
        return out

    def calendar_id(self, name: str) -> str:
        for cal_name, url in self.calendars():
            if cal_name == name:
                return url if url.endswith("/") else url + "/"
        url = self.home() + str(uuid.uuid4()).upper() + "/"
        body = f"""<?xml version="1.0" encoding="utf-8"?>
<c:mkcalendar xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:set><d:prop>
<d:displayname>{_xml_escape(name)}</d:displayname>
<c:supported-calendar-component-set><c:comp name="VEVENT"/></c:supported-calendar-component-set>
</d:prop></d:set></c:mkcalendar>"""
        self._request("MKCALENDAR", url, body, ok=(200, 201))
        return norm_url(url) + ("" if norm_url(url).endswith("/") else "/")

    # Aftaler ------------------------------------------------------------- #
    def list_events(self, cal_id: str, start: date, end: date) -> list[dict]:
        import icalendar
        import recurring_ical_events

        s_utc = datetime.combine(start, time(0), self.tz).astimezone(timezone.utc)
        e_utc = datetime.combine(end, time(0), self.tz).astimezone(timezone.utc)
        body = f"""<?xml version="1.0" encoding="utf-8"?>
<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
<d:prop><d:getetag/><c:calendar-data/></d:prop>
<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">
<c:time-range start="{s_utc:%Y%m%dT%H%M%SZ}" end="{e_utc:%Y%m%dT%H%M%SZ}"/>
</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>"""
        r = self._request("REPORT", cal_id, body, {"Depth": "1"})
        tree = ET.fromstring(r.content)
        out: list[dict] = []
        for resp in tree.findall("d:response", NS):
            href = self._href(resp)
            data = resp.find(".//c:calendar-data", NS)
            if not href or data is None or not (data.text or "").strip():
                continue
            event_id = norm_url(urljoin(cal_id, href))
            try:
                cal = icalendar.Calendar.from_ical(data.text)
                occurrences = recurring_ical_events.of(cal).between(start, end)
            except Exception:  # noqa: BLE001  En aftale, der ikke kan læses, springes over
                continue
            for ev in occurrences:
                out.append(self._to_outlook(ev, event_id))
        return out

    def _to_outlook(self, ev, event_id: str) -> dict:
        start = ev.decoded("DTSTART")
        end = ev.decoded("DTEND") if "DTEND" in ev else None
        all_day = not isinstance(start, datetime)
        if all_day:
            end = end or (start + timedelta(days=1))
            s_txt, e_txt = f"{start.isoformat()}T00:00:00", f"{end.isoformat()}T00:00:00"
        else:
            if end is None:
                end = start + (ev.decoded("DURATION") if "DURATION" in ev else timedelta(hours=1))
            s_txt, e_txt = self._local(start), self._local(end)
        return {
            "id": event_id,
            "subject": str(ev.get("SUMMARY", "") or ""),
            "isAllDay": all_day,
            "start": {"dateTime": s_txt},
            "end": {"dateTime": e_txt},
        }

    def _local(self, value: datetime) -> str:
        if value.tzinfo is None:
            value = value.replace(tzinfo=self.tz)
        return value.astimezone(self.tz).replace(tzinfo=None).isoformat(timespec="seconds")

    def create_event(self, cal_id: str, body: dict) -> str:
        uid = f"{uuid.uuid4()}@aula-kalender-agent"
        url = norm_url(cal_id + uid.split("@")[0] + ".ics")
        self._request("PUT", url, to_ics(body, uid, self.tz), {"Content-Type": "text/calendar; charset=utf-8",
                                                                "If-None-Match": "*"}, ok=(200, 201, 204))
        return url

    def update_event(self, event_id: str, body: dict) -> None:
        # Adressen er <uid>.ics for aftaler, agenten selv har oprettet.
        uid = unquote(event_id.rstrip("/").rsplit("/", 1)[-1])
        uid = (uid[:-4] if uid.endswith(".ics") else uid) + "@aula-kalender-agent"
        # Findes aftalen ikke længere (slettet på telefonen), meldes det som hos Outlook, så agenten
        # opretter den på ny og husker den nye adresse. Kan serveren ikke svare på HEAD, skrives der bare.
        try:
            status = self._request("HEAD", event_id, ok=(200, 204, 400, 404, 405, 410, 501)).status_code
        except CalDavError:
            status = 0
        if status in (404, 410):
            raise CalDavError(f"CalDAV PUT {event_id}: 404 aftalen findes ikke længere")
        self._request("PUT", event_id, to_ics(body, uid, self.tz), {"Content-Type": "text/calendar; charset=utf-8"},
                      ok=(200, 201, 204))

    def delete_event(self, event_id: str) -> None:
        self._request("DELETE", event_id, ok=(200, 204, 404, 410))

    # Mail ---------------------------------------------------------------- #
    def send_mail(self, to: str, subject: str, html: str) -> None:
        if not self.mail:
            raise CalDavError("Der er ikke sat en mailserver op til ugemailen.")
        self.mail.send(to, subject, html)


def _xml_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_ics(body: dict, uid: str, tz: ZoneInfo) -> bytes:
    """Oversætter en aftale i Outlooks form (fra build_event i agent.py) til iCalendar."""
    import icalendar

    cal = icalendar.Calendar()
    cal.add("prodid", PRODID)
    cal.add("version", "2.0")
    ev = icalendar.Event()
    ev.add("uid", uid)
    ev.add("dtstamp", datetime.now(timezone.utc))
    ev.add("summary", body.get("subject", ""))
    content = (body.get("body") or {}).get("content")
    if content:
        ev.add("description", content)
    loc = (body.get("location") or {}).get("displayName")
    if loc:
        ev.add("location", loc)
    start = (body.get("start") or {}).get("dateTime", "")
    end = (body.get("end") or {}).get("dateTime", "")
    if body.get("isAllDay"):
        s = date.fromisoformat(start[:10])
        e = date.fromisoformat(end[:10]) if end else s + timedelta(days=1)
        ev.add("dtstart", s)
        ev.add("dtend", e if e > s else s + timedelta(days=1))
    else:
        s = datetime.fromisoformat(start[:19]).replace(tzinfo=tz).astimezone(timezone.utc)
        e = datetime.fromisoformat(end[:19]).replace(tzinfo=tz).astimezone(timezone.utc) if end else s + timedelta(hours=1)
        ev.add("dtstart", s)
        ev.add("dtend", e)
    ev.add("transp", "TRANSPARENT" if body.get("showAs") == "free" else "OPAQUE")
    ev.add(MARKER, "1")
    if body.get("isReminderOn") and body.get("reminderMinutesBeforeStart") is not None:
        alarm = icalendar.Alarm()
        alarm.add("action", "DISPLAY")
        alarm.add("description", body.get("subject", "Påmindelse"))
        alarm.add("trigger", timedelta(minutes=-int(body["reminderMinutesBeforeStart"])))
        ev.add_component(alarm)
    cal.add_component(ev)
    return cal.to_ical()


class SmtpMail:
    """Sender ugemailen over SMTP med STARTTLS (iCloud: smtp.mail.me.com, port 587)."""

    def __init__(self, host: str, port: int, username: str, password: str, sender: str, timeout: float = 60):
        self.host, self.port, self.username, self.password, self.sender = host, port, username, password, sender
        self.timeout = timeout

    def _connect(self) -> smtplib.SMTP:
        smtp = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(self.username, self.password)
        return smtp

    def check(self) -> str | None:
        """Logger ind uden at sende noget. Returnerer en fejltekst eller None."""
        try:
            with self._connect():
                return None
        except smtplib.SMTPAuthenticationError:
            return "mailserveren afviste login (forkert mailadresse eller adgangskode)"
        except (OSError, smtplib.SMTPException) as e:
            return str(e) or e.__class__.__name__

    def send(self, to: str, subject: str, html: str) -> None:
        msg = EmailMessage()
        msg["From"] = self.sender
        msg["To"] = to
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid(domain=self.sender.rsplit("@", 1)[-1] or None)
        msg.set_content("Ugemailen fra Aula-kalenderagenten kan kun vises som HTML.")
        msg.add_alternative(html, subtype="html")
        with self._connect() as smtp:
            smtp.send_message(msg)
