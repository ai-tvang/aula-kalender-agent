"""Røgtest på en rigtig Mac (GitHub Actions macos): nøgleringen, Apple Vision og launchd-filen.
Kør: python tests/ci/smoke_mac.py <repo>"""
import plistlib
import subprocess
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


check("Platform: Mac", agent.IS_MAC, sys.platform)
err = agent.check_protection()
check("Nøglering: gem, læs og slet (også i flere dele)", err is None, err or "")

# Apple Vision på et billede med dansk tekst
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

img = Path(tempfile.mkdtemp()) / "invitation.png"
im = Image.new("RGB", (1400, 360), "white")
d = ImageDraw.Draw(im)
font = None
for f in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
    try:
        font = ImageFont.truetype(f, 64)
        break
    except OSError:
        pass
d.text((40, 40), "Invitation til Emmas fødselsdag", fill="black", font=font)
d.text((40, 160), "Lørdag den 14. marts kl. 14-17. Svar på Aula.", fill="black", font=font)
im.save(img)
import Vision  # noqa: E402

req = Vision.VNRecognizeTextRequest.alloc().init()
sup = req.supportedRecognitionLanguagesAndReturnError_(None)
langs = list(sup[0] if isinstance(sup, tuple) else sup or [])
print("Vision-sprog:", ", ".join(langs))
print("Dansk understøttet:", "da-DK" in langs)
res = agent.ocr_images([img]) or {}
text = res.get(img, "")
print("Læst tekst:", repr(text))
check("Vision: læser teksten", "Emmas" in text and "14" in text, text[:80])
check("Vision: æ/ø/å læst rigtigt", "fødselsdag" in text and "Lørdag" in text, "kræver dansk i Vision" if "da-DK" not in langs else "")

# launchd-filen er gyldig for macOS
data = plistlib.dumps(agent.launchd_plist("/Users/x/.local/bin/uv", "Sunday", "07:00"))
p = Path(tempfile.mkdtemp()) / "test.plist"
p.write_bytes(data)
r = subprocess.run(["plutil", "-lint", str(p)], capture_output=True, text=True)
check("launchd: plutil godkender filen", r.returncode == 0, r.stdout.strip())

print("\n" + ("Alle Mac-røgtests bestået" if not fails else f"{fails} fejl"))
sys.exit(1 if fails else 0)
