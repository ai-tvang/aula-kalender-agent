# Testplan for Mac (til en frivillig tester)

[Tilbage til Mac](mac.md)

Tak fordi du vil prøve agenten på Mac. Den er bygget og testet uden en rigtig Mac, så det er de ting nedenfor, der skal prøves. Det tager ca. 30-45 minutter. Testtilstanden skriver intet i kalenderen og sender ingen mail, før du selv beder om det.

## Du skal bruge

- En Mac med macOS 13 eller nyere. Skriv versionen ned (Apple-menuen > Om denne Mac).
- Aula som forælder og MitID-appen.
- Et Apple-ID med iCloud Mail og en app-specifik adgangskode (se [iCloud-kalender](icloud.md)).
- Et Claude-abonnement (Pro eller Max), et ChatGPT-abonnement eller en API-nøgle.

## 1. Installation i testtilstand

Åbn Terminal (cmd + mellemrum, skriv Terminal) og kør:

```
export AULA_AGENT_BRANCH=mac-version AULA_AGENT_TEST=1 AULA_AGENT_DIR="$HOME/Aula-test"
curl -fsSL https://raw.githubusercontent.com/ai-tvang/aula-kalender-agent/mac-version/install.sh | bash
```

Vælg din AI. Kalenderen skal blive iCloud af sig selv (har du Outlook installeret, bliver du spurgt). Notér:

- [ ] Blev uv, Python og evt. Claude Code eller Codex installeret uden fejl?
- [ ] Virkede MitID-login?
- [ ] Fandt den dine børn og klasser rigtigt?
- [ ] Valgte den iCloud, og foreslog den dit Apple-ID?
- [ ] Blev iCloud-login (Apple-ID + app-specifik adgangskode) godkendt? Fandt eller oprettede den kalenderen "Skole og fritid"?
- [ ] Blev iCloud Mail godkendt?
- [ ] Kom tørkørslen igennem? Den slutter med "Tørkørsel færdig" og en sti til ugemailen.
- [ ] Spurgte macOS om lov til nøgleringen? Hvad stod der?

Åbn ugemailen fra tørkørslen: `open ~/Aula-test/runs/*/ugemail.html`

## 2. Tekst i billeder

I `~/Aula-test/logs/agent.log`: står der "tekstgenkendelse" eller "Vision"? Står der, at dansk mangler? Var der invitationer som billeder i Aula, og kom deres tekst med?

## 3. Rigtig kørsel mod iCloud

Siger Terminal "command not found: uv", så kør først `export PATH="$HOME/.local/bin:$PATH"`.

```
cd ~/Aula-test && uv run agent.py weekly --days 30
```

- [ ] Kom aftalerne i kalenderen "Skole og fritid" på iPhone og Mac, med tid, sted og påmindelse?
- [ ] Kom ugemailen frem, og ser den rigtig ud?
- [ ] Kør kommandoen igen: kommer der dubletter? (Det skal der ikke.)
- [ ] Slet én aftale på iPhone og kør igen: kommer den tilbage? (Det skal den.)

## 4. Ugentlig kørsel og genveje

```
cd ~/Aula-test && uv run agent.py planlaeg
```

- [ ] Står der "agenten kører hver søndag kl. 07:00"?
- [ ] Find genvejene med Spotlight (søg på "Aula-agent"). Åbner **Aula-agent kør nu** et Terminal-vindue, og kører den?
- [ ] Spurgte macOS om lov til noget, da genvejen blev åbnet?
- [ ] Test baggrundskørslen uden at vente til søndag: `launchctl kickstart -k gui/$(id -u)/dk.aula-kalender-agent.ugentlig`. Står der noget nyt i `~/Aula-test/logs/agent.log` eller `logs/baggrund.log`? (Den kører kun, hvis ugens kørsel mangler; ellers stopper den stille.)

## 5. Ryd op

```
launchctl bootout gui/$(id -u)/dk.aula-kalender-agent.ugentlig
rm ~/Library/LaunchAgents/dk.aula-kalender-agent.ugentlig.plist
rm -r ~/Applications/Aula-agent ~/Aula-test
```

Fjern den app-specifikke adgangskode på account.apple.com, hvis du ikke vil bruge agenten videre, og slet posterne **aula-kalender-agent** i appen Nøglering.

## Send svar

Skriv i [Discussions](https://github.com/ai-tvang/aula-kalender-agent/discussions) eller direkte til Thomas: macOS-version, Intel eller Apple-chip, AI, og svarene på punkterne ovenfor. Kopiér fejltekster fra Terminal, men **fjern navne fra Aula** først.
