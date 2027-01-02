"""Røgtest på en rigtig Windows (GitHub Actions windows): DPAPI og opdagelse af iCloud/Outlook.
Kør: python tests/ci/smoke_windows.py <repo>"""
import sys
import tempfile
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo))
import agent  # noqa: E402

fails = 0


def check(name, cond, info=""):
    global fails
    print(("OK   " if cond else "FEJL ") + name + (f"  ({info})" if info else ""))
    fails += not cond


check("Platform: Windows", agent.IS_WINDOWS, sys.platform)
check("DPAPI: krypter og læs tilbage", agent.check_protection() is None)
f = Path(tempfile.mkdtemp()) / "x.dat"
agent.write_secret(f, "hemmelig æøå")
raw = f.read_text(encoding="utf-8")
check("DPAPI: filen er krypteret", raw.startswith("DPAPI1:") and "hemmelig" not in raw)
check("DPAPI: læses tilbage", agent.read_secret(f) == "hemmelig æøå")
ic, ol = agent.icloud_installed(), agent.outlook_installed()
check("Opdagelse: iCloud/Outlook kan tjekkes uden fejl", isinstance(ic, bool) and isinstance(ol, bool), f"iCloud={ic}, Outlook={ol}")
print("\n" + ("Alle Windows-røgtests bestået" if not fails else f"{fails} fejl"))
sys.exit(1 if fails else 0)
