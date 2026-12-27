"""Test af Mac-versionen. Kører på Linux og Windows ved at lade som om, det er macOS:
nøgleringen, Apple Vision, launchctl og Terminal er erstattet af falske. Kør: python -I tests/test_mac.py <repo>

Det, der kun kan prøves på en rigtig Mac (nøgleringen, Vision, launchd, Spotlight), står i docs/mac-test.md.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
work = Path(tempfile.mkdtemp())
for f in ("agent.py", "caldav_kalender.py", "regler.md", "config.example.json", "koer.sh", "opsaet.sh", "install.sh"):
    shutil.copy(repo / f, work / f)
home = Path(tempfile.mkdtemp())
os.environ["HOME"] = str(home)

fails = 0


def check(name, cond):
    global fails
    print(("OK   " if cond else "FEJL ") + name)
    fails += not cond


# Falsk nøglering (keyring) -------------------------------------------------
store: dict = {}
fake_keyring = types.ModuleType("keyring")
fake_keyring.set_password = lambda svc, acc, pw: store.__setitem__((svc, acc), pw)
fake_keyring.get_password = lambda svc, acc: store.get((svc, acc))


def _del(svc, acc):
    if (svc, acc) not in store:
        raise KeyError(acc)
    del store[(svc, acc)]


fake_keyring.delete_password = _del
sys.modules["keyring"] = fake_keyring

# Standardbibliotekets og agentens moduler indlæses først med den rigtige platform; kun agent.py ser "darwin".
import sysconfig  # noqa: E402

sysconfig.get_config_vars()
import zoneinfo, httpx, msal, bs4, plistlib, smtplib, xml.etree.ElementTree  # noqa: E401,E402,F401

real_platform = sys.platform
sys.platform = "darwin"
sys.path.insert(0, str(work))
import agent  # noqa: E402

sys.platform = real_platform

check("Mac: genkendt som Mac", agent.IS_MAC and not agent.IS_WINDOWS)
check("Mac: uv run uden --python-preference", agent.RUN == "uv run agent.py")
check("Mac: vejledning nævner Terminal og Spotlight, ikke PowerShell og Start-menuen",
      "Terminal" in agent.AULA_LOGIN_HOW and "Spotlight" in agent.AULA_LOGIN_HOW
      and "PowerShell" not in agent.AULA_LOGIN_HOW and "Start-menuen" not in agent.AULA_LOGIN_HOW)
check("Mac: log-sti med skråstreg", agent.LOG_PATH == "logs/agent.log")
check("Mac: AI-vejledning nævner Terminal", "Terminal" in agent.ai_login_how({"ai_mode": "codex"}))
check("Mac: API-hint nævner Spotlight", "Spotlight" in agent.API_HINT)

# Nøgleringen
long = "hemmeligt æøå " + "x" * 5000
ref = agent.protect_text(long)
check("Nøglering: kun en henvisning gemmes, delt i flere poster", ref.startswith("KEYCHAIN1:") and long not in ref
      and ref.endswith(":3") and len(store) == 3)
check("Nøglering: læses tilbage", agent.unprotect_text(ref) == long)
f = work / "test.dat"
agent.write_secret(f, "første")
agent.write_secret(f, "anden")
check("Nøglering: gammel post slettes, når filen skrives igen", agent.read_secret(f) == "anden" and len(store) == 4)
agent.forget_secret(ref)
check("Nøglering: forget_secret sletter alle dele", len(store) == 1)
store.clear()
try:
    agent.read_secret(f); missing = False
except agent.SecretUnreadable as e:
    missing = "nøgleringen" in str(e)
check("Nøglering: mangler posten -> SecretUnreadable med forklaring", missing)
check("Nøglering: selvtest virker og efterlader intet", agent.check_protection() is None and not store)
check("Nøglering: Windows-filer (DPAPI1:) og ukrypteret tekst læses stadig som før",
      agent.unprotect_text("almindelig tekst") == "almindelig tekst")

# Notifikation i stedet for skrivebordet
calls = []
real_run = agent.subprocess.run
agent.subprocess.run = lambda args, **kw: calls.append(args) or types.SimpleNamespace(returncode=0, stdout="", stderr="")
agent.desktop_notice('Aula-login er udløbet\n\nSådan gør du: "noget"')
check("Mac: besked i agent-mappen og notifikation", (agent.BASE / "AULA-AGENT - HANDLING KRÆVET.txt").exists()
      and calls and calls[0][0] == "osascript" and "Aula-login er udløbet" in calls[0][2])

# Installation af Claude Code og Codex med udbydernes scripts
calls.clear()
agent.run_install_script("https://claude.ai/install.sh")
check("Mac: Claude Code installeres med curl | bash", calls == [["bash", "-c", "curl -fsSL https://claude.ai/install.sh | bash"]])
check("Mac: officielle adresser", agent.INSTALL_URLS[("Codex", False)] == "https://chatgpt.com/codex/install.sh")

# find_claude og find_codex finder programmer uden for stien (launchd har en kort sti)
(home / ".local" / "bin").mkdir(parents=True)
for name in ("claude", "codex"):
    exe = home / ".local" / "bin" / name
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
real_which = agent.shutil.which
agent.shutil.which = lambda x: None
check("Mac: claude findes i ~/.local/bin", agent.find_claude({}) == str(home / ".local" / "bin" / "claude"))
check("Mac: codex findes i ~/.local/bin (ikke kun .exe)", agent.find_codex({}) == str(home / ".local" / "bin" / "codex"))
agent.shutil.which = real_which

# Apple Vision (falsk) -------------------------------------------------------
class Obs:
    def __init__(s, t): s.t = t
    def topCandidates_(s, n): return [types.SimpleNamespace(string=lambda: s.t)]


class Req:
    langs = None
    @classmethod
    def alloc(cls): return cls()
    def init(s): return s
    def setRecognitionLevel_(s, x): pass
    def setUsesLanguageCorrection_(s, x): pass
    def supportedRecognitionLanguagesAndReturnError_(s, e): return (["en-US", "da-DK"], None)
    def setRecognitionLanguages_(s, l): Req.langs = l
    def results(s): return [Obs("Indbydelse til Emmas fødselsdag"), Obs("lørdag kl. 14")]


class Handler:
    @classmethod
    def alloc(cls): return cls()
    def initWithURL_options_(s, url, o): s.url = url; return s
    def performRequests_error_(s, reqs, e): return (True, None)


vision = types.ModuleType("Vision")
vision.VNRecognizeTextRequest = Req
vision.VNImageRequestHandler = Handler
vision.VNRequestTextRecognitionLevelAccurate = 1
foundation = types.ModuleType("Foundation")
foundation.NSURL = types.SimpleNamespace(fileURLWithPath_=lambda p: p)
sys.modules["Vision"], sys.modules["Foundation"] = vision, foundation
img = work / "invitation.png"
from PIL import Image  # noqa: E402

Image.new("RGB", (40, 20), "white").save(img)
res = agent.ocr_images([img])
check("Vision: teksten læses lokalt på dansk", res == {img: "Indbydelse til Emmas fødselsdag\nlørdag kl. 14"}
      and Req.langs == ["da-DK", "en-US"])
check("Vision: midlertidig PNG slettes", not (work / "invitation.png.ocr.png").exists())
Req.supportedRecognitionLanguagesAndReturnError_ = lambda s, e: (["en-US"], None)
agent._ocr_state.clear()
agent.ocr_images([img])
check("Vision uden dansk: advarsel i ugemailen", agent._ocr_state.get("warned") and "macOS" in (agent.ocr_problem() or ""))
agent._ocr_state.clear()
del sys.modules["Vision"]
sys.modules["Vision"] = None  # import fejler
check("Vision mangler: ingen OCR, ingen fejl", agent.ocr_images([img]) is None and agent._ocr_state.get("unavailable"))
agent._ocr_state.clear()

# Ugentlig kørsel (launchd) og genveje --------------------------------------

cfg = json.loads((repo / "config.example.json").read_text(encoding="utf-8"))
cfg["calendar_provider"] = "icloud"
calls.clear()
agent.os.getuid = lambda: 501
agent.shutil.which = lambda x: "/Users/test/.local/bin/uv" if x == "uv" else None
rc = agent.cmd_schedule(cfg, None, None)
plist = plistlib.loads(agent.launchd_file().read_bytes())
check("launchd: kørsel oprettet og startet", rc == 0 and ["launchctl", "bootstrap", "gui/501", str(agent.launchd_file())] in calls)
check("launchd: søndag kl. 7, ved login og med --indhent", plist["StartCalendarInterval"] == {"Weekday": 0, "Hour": 7, "Minute": 0}
      and plist["RunAtLoad"] is True and plist["ProgramArguments"] == ["/Users/test/.local/bin/uv", "run", "agent.py", "weekly",
                                                                     "--indhent", "Sunday", "07:00"]
      and plist["WorkingDirectory"] == str(agent.BASE))
check("launchd: stien har ~/.local/bin og Homebrew", str(home / ".local" / "bin") in plist["EnvironmentVariables"]["PATH"]
      and "/opt/homebrew/bin" in plist["EnvironmentVariables"]["PATH"])
calls.clear()
agent.cmd_schedule(cfg, None, None)
plist2 = plistlib.loads(agent.launchd_file().read_bytes())
check("launchd: genkørsel uden dag/tid beholder den gamle og genstarter", plist2 == plist
      and calls[0][:2] == ["launchctl", "bootout"])
agent.cmd_schedule(cfg, "Monday", "06:30")
plist3 = plistlib.loads(agent.launchd_file().read_bytes())
check("launchd: dag og tid kan ændres", plist3["StartCalendarInterval"] == {"Weekday": 1, "Hour": 6, "Minute": 30}
      and plist3["ProgramArguments"][-2:] == ["Monday", "06:30"])
check("launchd: ukendt dag afvises", agent.cmd_schedule(cfg, "Søndag", "07:00") == 1)
apps = home / "Applications" / "Aula-agent"
names = sorted(x.name for x in apps.iterdir())
check("Genveje: fem .command-filer med iCloud-login", names == sorted([
    "Aula-agent kør nu.command", "Aula-agent log ind på Aula igen.command", "Aula-agent log ind på iCloud igen.command",
    "Aula-agent opsætning.command", "Aula-agent åbn mappen.command"]))
kor = (apps / "Aula-agent kør nu.command").read_text(encoding="utf-8")
check("Genveje: kan køres og kører koer.sh i agent-mappen", kor.startswith("#!/bin/bash")
      and f"cd '{agent.BASE}' && bash ./koer.sh weekly" in kor
      and (apps / "Aula-agent kør nu.command").stat().st_mode & stat.S_IXUSR)
check("Genveje: iCloud-login kører login-kalender", "login-kalender weekly" in
      (apps / "Aula-agent log ind på iCloud igen.command").read_text(encoding="utf-8"))
cfg["calendar_provider"] = "outlook"
agent.mac_shortcuts(cfg)
check("Genveje: skift til Outlook fjerner iCloud-genvejen", not (apps / "Aula-agent log ind på iCloud igen.command").exists()
      and "login-outlook" in (apps / "Aula-agent log ind på Outlook igen.command").read_text(encoding="utf-8"))
agent.subprocess.run = real_run
agent.shutil.which = real_which

# Skal-scripts: syntaks og forløb med falske programmer -----------------------
for sh in ("install.sh", "opsaet.sh", "koer.sh"):
    r = subprocess.run(["bash", "-n", str(work / sh)], capture_output=True, text=True)
    check(f"{sh}: gyldig bash", r.returncode == 0)

fake = Path(tempfile.mkdtemp())
log = fake / "kald.txt"


def tool(name, body):
    f = fake / name
    f.write_text("#!/bin/bash\n" + body + "\n")
    f.chmod(0o755)


tool("uname", 'echo Darwin')
tool("uv", f'echo "uv $*" >> "{log}"; [ "$1" = "--version" ] && echo "uv 0.9"; exit 0')
tool("claude", f'echo "claude $*" >> "{log}"')
env = {**os.environ, "PATH": f"{fake}:/usr/bin:/bin", "HOME": str(home)}
env.pop("AULA_AGENT_TEST", None)


def run_setup(answers, *args, test=False):
    log.write_text("")
    e = dict(env)
    if test:
        e["AULA_AGENT_TEST"] = "1"
    r = subprocess.run(["bash", str(work / "opsaet.sh"), *args], input=answers, capture_output=True, text=True, env=e,
                       timeout=60)
    return r, log.read_text().splitlines()


(work / "config.json").unlink(missing_ok=True)
r, calls_sh = run_setup("1\n1\n")
check("opsaet.sh: ny installation med Claude og iCloud", "uv run agent.py opsaet --ai claude --kalender icloud" in calls_sh
      and r.returncode == 0)
check("opsaet.sh: første kørsel før den ugentlige kørsel", calls_sh.index("uv run agent.py weekly --days 30")
      < calls_sh.index("uv run agent.py planlaeg"))
r, calls_sh = run_setup("3\n2\n")
check("opsaet.sh: API-nøgle og Outlook", "uv run agent.py opsaet --api --kalender outlook" in calls_sh)
r, calls_sh = run_setup("1\n\n2\n", test=True)  # tomt kalendersvar gentager spørgsmålet
check("opsaet.sh testtilstand: tørkørsel og ingen ugentlig kørsel", "uv run agent.py weekly --days 30 --dry-run" in calls_sh
      and not any("planlaeg" in c for c in calls_sh))
check("opsaet.sh: kalender uden standard (Enter vælger ikke, næste svar gælder)",
      "uv run agent.py opsaet --ai claude --kalender outlook" in calls_sh)
(work / "config.json").write_text("{}")
r, calls_sh = run_setup("")
check("opsaet.sh genkørsel: ingen nye spørgsmål, guiden spørger selv", "uv run agent.py opsaet" in calls_sh
      and not any("--ai" in c or "--kalender" in c for c in calls_sh))
r, calls_sh = run_setup("", "--kun-genveje", "--dag", "Monday", "--tid", "06:30")
check("opsaet.sh --kun-genveje: kun ugentlig kørsel og genveje", calls_sh == ["uv run agent.py planlaeg --dag Monday --tid 06:30"]
      or calls_sh == ["uv --version", "uv run agent.py planlaeg --dag Monday --tid 06:30"])

# install.sh med en falsk GitHub (ZIP fra repoet)
zip_path = fake / "agent.zip"
with zipfile.ZipFile(zip_path, "w") as z:
    for f in ("agent.py", "caldav_kalender.py", "regler.md", "config.example.json", "koer.sh", "opsaet.sh", "install.sh"):
        z.write(work / f if f != "config.json" else work / f, f"aula-kalender-agent-main/{f}")
tool("curl", f'out=""; while [ $# -gt 0 ]; do [ "$1" = "-o" ] && out="$2"; shift; done; cp "{zip_path}" "$out"')
target = home / "Aula-test"
e = {**env, "AULA_AGENT_DIR": str(target), "AULA_AGENT_TEST": "1"}
log.write_text("")
r = subprocess.run(["bash", str(work / "install.sh")], input="1\n1\n", capture_output=True, text=True, env=e, timeout=60)
check("install.sh: henter, pakker ud og starter opsætningen", (target / "agent.py").exists() and r.returncode == 0
      and "uv run agent.py opsaet --ai claude --kalender icloud" in log.read_text())
check("install.sh: scripts kan køres", os.access(target / "opsaet.sh", os.X_OK))
(target / "config.json").write_text("{}")
log.write_text("")
r = subprocess.run(["bash", str(work / "install.sh")], input="\n", capture_output=True, text=True, env=e, timeout=60)
check("install.sh: opdatering bevarer config.json og kører ikke guiden", (target / "config.json").read_text() == "{}"
      and "opsaet" not in log.read_text() and "opdateret" in r.stdout)
e2 = {**e, "AULA_AGENT_DIR": str(home / "Library" / "Mobile Documents" / "x")}
r = subprocess.run(["bash", str(work / "install.sh")], input="", capture_output=True, text=True, env=e2, timeout=60)
check("install.sh: stopper i iCloud Drive", r.returncode != 0 and "iCloud Drive" in r.stdout)

print("\n" + ("Alle Mac-tests bestået" if not fails else f"{fails} fejl"))
sys.exit(1 if fails else 0)
