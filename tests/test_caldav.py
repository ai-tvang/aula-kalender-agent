"""Test af iCloud/CalDAV-kalenderen mod en rigtig CalDAV-server (Radicale) på denne computer.

Kør: python -I tests/test_caldav.py <repo-mappe>
Kræver Radicale (pip install radicale) ud over agentens egne pakker. Intet sendes ud på nettet;
mailserveren er erstattet af en falsk.
"""
import builtins
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
try:
    import radicale  # noqa: F401
except ImportError:
    print("Springer over: Radicale er ikke installeret (pip install radicale)")
    sys.exit(0)

work = Path(tempfile.mkdtemp())
for f in ("agent.py", "caldav_kalender.py", "regler.md", "config.example.json"):
    shutil.copy(repo / f, work / f)
sys.path.insert(0, str(work))
import agent  # noqa: E402
import caldav_kalender as ck  # noqa: E402

fails = 0


def check(name, cond):
    global fails
    print(("OK   " if cond else "FEJL ") + name)
    fails += not cond


# Radicale med én bruger -----------------------------------------------------
srv = Path(tempfile.mkdtemp())
with socket.socket() as so:
    so.bind(("127.0.0.1", 0))
    port = so.getsockname()[1]
(srv / "users").write_text("forælder@icloud.com:hemmelig-kode\nnavn@gmail.com:abcdefghijklmnop\n", encoding="utf-8")
(srv / "config").write_text(f"""[server]
hosts = 127.0.0.1:{port}
[auth]
type = htpasswd
htpasswd_filename = {srv / 'users'}
htpasswd_encryption = plain
[storage]
filesystem_folder = {srv / 'data'}
[rights]
type = owner_only
[logging]
level = warning
""", encoding="utf-8")
proc = subprocess.Popen([sys.executable, "-m", "radicale", "--config", str(srv / "config")],
                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
URL = f"http://127.0.0.1:{port}/"
for _ in range(100):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        break
    except OSError:
        time.sleep(0.1)

try:
    TZ = agent.TZ
    USER, PW = "forælder@icloud.com", "hemmelig-kode"
    cal = ck.CalDavCalendar(URL, USER, PW, TZ, login_error=agent.CalendarLoginRequired)

    # Opdagelse og kalender
    home = cal.home()
    check("CalDAV: finder kalender-hjemmet", home.startswith(URL) and home.endswith("/"))
    cid = cal.calendar_id("Skole og fritid")
    check("CalDAV: opretter kalenderen", any(n == "Skole og fritid" for n, _ in cal.calendars()))
    check("CalDAV: finder samme kalender igen", cal.calendar_id("Skole og fritid") == cid)

    # Aftaler bygget af agenten (samme form som til Outlook)
    cfg = json.loads((repo / "config.example.json").read_text(encoding="utf-8"))
    kid = cfg["children"][0]["name"]
    d = date.today() + timedelta(days=3)
    timed = agent.build_event(cfg, dict(title="Forældremøde", date=d.isoformat(), start="17:00", end="18:30",
                                         location="Klasselokalet", notes="Husk kaffe", source="Aula", children=[kid]))
    allday = agent.build_event(cfg, dict(title="Juleferie", date=d.isoformat(),
                                          end_date=(d + timedelta(days=2)).isoformat(), children=[kid]))
    t_id = cal.create_event(cid, timed)
    a_id = cal.create_event(cid, allday)
    evs = {e["id"]: e for e in cal.list_events(cid, d - timedelta(days=1), d + timedelta(days=5))}
    check("CalDAV: begge aftaler kan læses igen med samme id", set(evs) == {t_id, a_id})
    t, a = evs.get(t_id, {}), evs.get(a_id, {})
    check("CalDAV: tid i dansk tid", t.get("start", {}).get("dateTime") == f"{d.isoformat()}T17:00:00"
          and t.get("end", {}).get("dateTime") == f"{d.isoformat()}T18:30:00" and t.get("isAllDay") is False)
    check("CalDAV: titel med barnets mærke", t.get("subject", "").startswith("[") and "Forældremøde" in t.get("subject", ""))
    check("CalDAV: heldag over tre dage, slutdato udelukket som i Outlook", a.get("isAllDay") is True
          and a["start"]["dateTime"] == f"{d.isoformat()}T00:00:00"
          and a["end"]["dateTime"] == f"{(d + timedelta(days=3)).isoformat()}T00:00:00")
    raw = cal.http.get(t_id).text
    check("CalDAV: påmindelse 60 min før, optaget, sted og noter", "TRIGGER:-PT1H" in raw and "TRANSP:OPAQUE" in raw
          and "LOCATION:Klasselokalet" in raw and "Husk kaffe" in raw and "X-AULA-AGENT" in raw)
    raw_a = cal.http.get(a_id).text
    check("CalDAV: heldag vises som ledig, påmindelse aftenen før", "TRANSP:TRANSPARENT" in raw_a and "TRIGGER:-PT6H" in raw_a)

    # Ugemailens oversigt virker på aftaler fra iCloud
    notes = agent.calendar_day_notes(cfg, list(evs.values()), d, d + timedelta(days=2))
    check("CalDAV: aftalerne står på dagen i ugemailen", "kl. 17.00 Forældremøde" in str(notes.get(d.isoformat(), {}))
          and "Juleferie" in str(notes.get((d + timedelta(days=2)).isoformat(), {})))

    # Opdater, slet og slettet i kalenderen
    timed2 = dict(timed, subject=timed["subject"].replace("Forældremøde", "Forældremøde (flyttet)"))
    cal.update_event(t_id, timed2)
    evs = {e["id"]: e for e in cal.list_events(cid, d - timedelta(days=1), d + timedelta(days=5))}
    check("CalDAV: opdatering beholder id og ændrer titlen", "flyttet" in evs.get(t_id, {}).get("subject", ""))
    cal.delete_event(a_id)
    cal.delete_event(a_id)
    evs = {e["id"]: e for e in cal.list_events(cid, d - timedelta(days=1), d + timedelta(days=5))}
    check("CalDAV: sletning, også af en aftale der allerede er væk", a_id not in evs and t_id in evs)
    try:
        cal.update_event(a_id, allday); upd = "ingen fejl"
    except RuntimeError as e:
        upd = str(e)
    check("CalDAV: opdatering af slettet aftale giver ' 404 ' som hos Outlook", " 404 " in upd)

    # Agentens egen upsert med iCloud: ny, uændret, slettet i kalenderen -> oprettes igen
    state = {"events": {}}
    item = dict(title="Skole-hjem-samtale", date=d.isoformat(), start="14:00", end="14:20", children=[kid])
    r1 = agent.upsert(cal, cid, state, cfg, "aula:samtale", item, "aula", False)
    r2 = agent.upsert(cal, cid, state, cfg, "aula:samtale", item, "aula", False)
    cal.delete_event(state["events"]["aula:samtale"]["id"])
    r3 = agent.upsert(cal, cid, state, cfg, "aula:samtale", dict(item, end="14:30"), "aula", False)
    evs = cal.list_events(cid, d - timedelta(days=1), d + timedelta(days=5))
    check("upsert: ny, uændret, oprettes igen efter sletning i kalenderen", (r1, r2, r3) == ("ny", "uændret", "ny")
          and sum("Skole-hjem-samtale" in e["subject"] for e in evs) == 1)
    managed = {rec["id"]: k for k, rec in state["events"].items()}
    ex = [agent.existing_event(e, managed, state) for e in evs]
    check("existing_event: kender agentens egne aftaler i iCloud", any(x["key"] == "aula:samtale" for x in ex))

    # Gentagne aftaler (fx lagt ind på iPhone) foldes ud
    rid = cid + "gentaget.ics"
    rec_ics = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//test//DA\r\nBEGIN:VEVENT\r\nUID:gentaget\r\n"
               f"DTSTAMP:20260101T000000Z\r\nDTSTART;VALUE=DATE:{d:%Y%m%d}\r\nRRULE:FREQ=DAILY;COUNT=3\r\n"
               "SUMMARY:Svømning\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")
    cal.http.put(rid, content=rec_ics.encode(), headers={"Content-Type": "text/calendar"})
    evs = cal.list_events(cid, d, d + timedelta(days=5))
    check("CalDAV: gentagen aftale giver én pr. dag", sum(e["subject"] == "Svømning" for e in evs) == 3)

    # Forkert adgangskode -> login-fejl, som giver "log ind igen"-vejledning
    bad = ck.CalDavCalendar(URL, USER, "forkert", TZ, login_error=agent.CalendarLoginRequired)
    try:
        bad.home(); got = None
    except agent.CalendarLoginRequired as e:
        got = e
    check("CalDAV: forkert adgangskode -> CalendarLoginRequired", got is not None)

    # Agentens indgang med calendar_provider = icloud
    ck.ICLOUD_CALDAV_URL = URL
    agent.CALDAV_SECRET = work / "kalender_login.dat"
    icfg = dict(cfg, calendar_provider="icloud", caldav_username=USER)
    st = {"events": {}}
    seen = []
    real_notify = agent.notify_login
    agent.notify_login = lambda g, c, s, what, how: seen.append((what, how))
    check("iCloud: uden gemt adgangskode -> besked om login", agent.connect_calendar(icfg, st) is None
          and seen and seen[0][0] == "iCloud-login er udløbet" and "login-kalender" in seen[0][1])
    agent.notify_login = real_notify
    agent.write_secret(agent.CALDAV_SECRET, json.dumps({"password": PW}))
    c2 = agent.open_calendar(icfg)
    check("iCloud: åbner med gemt adgangskode", c2.calendar_id("Skole og fritid") == cid)
    check("iCloud: mail fra Apple-ID'et, når det er en iCloud-adresse", c2.mail and c2.mail.sender == USER
          and c2.mail.host == "smtp.mail.me.com" and c2.mail.port == 587 and c2.mail.username == USER)
    check("iCloud: login-kommando", agent.calendar_login_command(icfg) == "login-kalender")

    # Mail over SMTP (falsk server)
    sent = []

    class FakeSMTP:
        def __init__(s, host, port, timeout=None): sent.append(("connect", host, port))
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def ehlo(s): pass
        def starttls(s, context=None): sent.append(("tls", context is not None))
        def login(s, u, p): sent.append(("login", u, p))
        def send_message(s, m): sent.append(("msg", m["From"], m["To"], m["Subject"], m.get_body(("html",)).get_content()))
    ck.smtplib.SMTP = FakeSMTP
    c2.send_mail("modtager@hotmail.com", "Aula-agent uge 1: 2 aftaler", "<p>Æblegrød</p>")
    check("SMTP: STARTTLS, login med app-adgangskode og HTML-mail", ("tls", True) in sent and ("login", USER, PW) in sent
          and any(x[0] == "msg" and x[1] == USER and x[2] == "modtager@hotmail.com" and "Æblegrød" in x[4] for x in sent))

    # Guiden: iCloud valgt fra installationsscriptet
    cfg_g = json.loads(json.dumps(cfg))
    cfg_g.pop("notify_email", None)
    cfg_g["calendar_name"] = "Skole og fritid"
    answers = iter([USER, ""])  # Apple-ID, og Enter ved andet forsøg beholder det
    prompts = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        return next(answers)
    builtins.input = fake_input
    # Første adgangskode afvises; anden er rigtig, når mellemrum fjernes
    pw_tries = iter(["forkert", "hemmelig -kode "])
    agent.getpass.getpass = lambda prompt="": next(pw_tries)
    yes = iter([True])
    agent.ask_yes = lambda text, default=False: next(yes)
    ck.SmtpMail.check = lambda self: None
    agent.CALDAV_SECRET = work / "kalender_login2.dat"
    agent.setup_calendar(cfg_g, "icloud")
    check("Guide iCloud: provider gemt og mail sat", cfg_g["calendar_provider"] == "icloud"
          and cfg_g["caldav_username"] == USER and cfg_g["notify_email"] == USER)
    check("Guide iCloud: adgangskode gemt (uden mellemrum), ikke i config.json",
          json.loads(agent.read_secret(agent.CALDAV_SECRET))["password"] == "hemmelig-kode"
          and "hemmelig" not in json.dumps(cfg_g))
    check("Guide iCloud: Apple-ID er iCloud-adresse, så der spørges ikke om afsender",
          cfg_g.get("mail_from") == USER and len(prompts) == 2 and "Enter = behold" in prompts[1])

    # Apple-ID der ikke er en iCloud-adresse: der spørges om iCloud-mailadressen
    cfg_h = dict(cfg_g, caldav_username="")
    cfg_h.pop("mail_from")
    answers = iter(["navn@gmail.com", "navn@icloud.com"])
    prompts.clear()
    pw_tries = iter(["abcdefghijklmnop"])
    agent.CALDAV_SECRET = work / "kalender_login3.dat"
    agent.setup_calendar(cfg_h, "icloud")
    check("Guide iCloud: Gmail-Apple-ID -> spørger om iCloud-mailadresse", cfg_h["mail_from"] == "navn@icloud.com"
          and len(prompts) == 2 and "iCloud-mailadresse" in prompts[1])


    # iCloud-form: omdirigering til en anden server, og hjemmet som fuld adresse med :443
    import base64 as _b64
    import httpx
    seen_auth = []

    def icloud(req):
        seen_auth.append((req.url.host, req.headers.get("authorization")))
        if req.url.host == "caldav.icloud.com":
            return httpx.Response(301, headers={"location": "https://p42-caldav.icloud.com/"})
        path = req.url.path
        if req.method == "PROPFIND" and path == "/":
            return httpx.Response(207, text='<d:multistatus xmlns:d="DAV:"><d:response><d:href>/</d:href><d:propstat><d:prop>'
                                  '<d:current-user-principal><d:href>/123456/principal/</d:href></d:current-user-principal>'
                                  '</d:prop></d:propstat></d:response></d:multistatus>')
        if req.method == "PROPFIND" and path == "/123456/principal/":
            return httpx.Response(207, text='<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response>'
                                  '<d:href>/123456/principal/</d:href><d:propstat><d:prop><c:calendar-home-set>'
                                  '<d:href>https://p42-caldav.icloud.com:443/123456/calendars/</d:href></c:calendar-home-set>'
                                  '</d:prop></d:propstat></d:response></d:multistatus>')
        if req.method == "PROPFIND" and path == "/123456/calendars/":
            return httpx.Response(207, text='<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                                  '<d:response><d:href>/123456/calendars/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/>'
                                  '</d:resourcetype></d:prop></d:propstat></d:response>'
                                  '<d:response><d:href>/123456/calendars/home/</d:href><d:propstat><d:prop><d:displayname>Hjem'
                                  '</d:displayname><d:resourcetype><d:collection/><c:calendar/></d:resourcetype>'
                                  '<c:supported-calendar-component-set><c:comp name="VEVENT"/></c:supported-calendar-component-set>'
                                  '</d:prop></d:propstat></d:response>'
                                  '<d:response><d:href>/123456/calendars/tasks/</d:href><d:propstat><d:prop><d:displayname>Skole og fritid'
                                  '</d:displayname><d:resourcetype><d:collection/><c:calendar/></d:resourcetype>'
                                  '<c:supported-calendar-component-set><c:comp name="VTODO"/></c:supported-calendar-component-set>'
                                  '</d:prop></d:propstat></d:response></d:multistatus>')
        if req.method == "MKCALENDAR":
            return httpx.Response(201)
        return httpx.Response(500, text=f"uventet {req.method} {path}")

    real_icloud_url = "https://caldav.icloud.com/"
    ic = ck.CalDavCalendar(real_icloud_url, "a@icloud.com", "pw", TZ, login_error=agent.CalendarLoginRequired,
                           transport=httpx.MockTransport(icloud))
    new_id = ic.calendar_id("Skole og fritid")
    want = "Basic " + _b64.b64encode(b"a@icloud.com:pw").decode()
    check("iCloud-form: login sendes også til p42-serveren efter omdirigering",
          all(a == want for _, a in seen_auth) and any(h == "p42-caldav.icloud.com" for h, _ in seen_auth))
    check("iCloud-form: hjemmet uden :443, påmindelseslister (VTODO) bruges ikke, ny kalender oprettes",
          ic.home() == "https://p42-caldav.icloud.com:443/123456/calendars/"
          and new_id.startswith("https://p42-caldav.icloud.com/123456/calendars/") and new_id.endswith("/")
          and "tasks" not in new_id)

    check("Ukendt kalender afvises stadig", agent.CALENDAR_PROVIDERS == ("outlook", "icloud", "caldav"))
finally:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    shutil.rmtree(srv, ignore_errors=True)

print("\n" + ("Alle CalDAV-tests bestået" if not fails else f"{fails} fejl"))
sys.exit(1 if fails else 0)
