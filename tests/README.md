# Tests

Tests med falske svar fra Aula, Outlook og Claude. Intet rigtigt login bruges, og intet sendes.

Kør fra repo-mappen (kræver `httpx`, `msal` og `beautifulsoup4`):

```
python -I tests/test_agent.py .
python -I tests/test_guide.py .
python -I tests/test_security.py .
python -I tests/test_caldav.py .
python -I tests/test_mac.py .
```

`test_caldav.py` starter en rigtig CalDAV-server (Radicale) på computeren og tester iCloud-kalenderen mod den. Den kræver `pip install radicale` og springer over, hvis Radicale mangler. Mailserveren er en falsk.

Windows-krypteringen (DPAPI) er erstattet af en falsk i `test_security.py`. Den rigtige testes af `agent.py opsaet`, som stopper med en fejl, hvis krypteringen ikke virker.


`test_mac.py` lader som om, det er en Mac: nøgleringen, Apple Vision, launchctl og programmerne i skal-scriptene er falske. Den tester også `install.sh` og `opsaet.sh` med bash. Det, der kun kan prøves på en rigtig Mac, står i `docs/mac-test.md`.
