"""Installerer agentens pakker (fra blokken øverst i agent.py) i den Python, der kører scriptet.
Bruges af GitHub Actions. Pakker med "; sys_platform == 'darwin'" installeres kun på Mac."""
import re
import subprocess
import sys
import tomllib
from pathlib import Path

text = Path(sys.argv[1], "agent.py").read_text(encoding="utf-8")
block = re.search(r"^# /// script\n(.*?)^# ///$", text, re.S | re.M).group(1)
meta = tomllib.loads("\n".join(line[2:] if line.startswith("# ") else line[1:] for line in block.splitlines()))
deps = meta["dependencies"] + sys.argv[2:]
print("Installerer:", deps)
subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", *deps], check=True)
