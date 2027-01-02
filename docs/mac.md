# Mac

[Tilbage til forsiden](../README.md)

> **Status:** Mac-versionen er ny og endnu ikke prøvet på en rigtig Mac. Den er testet på en anden computer med falske versioner af nøgleringen, tekstgenkendelsen og launchd. Prøver du den, så skriv gerne i [Discussions](https://github.com/ai-tvang/aula-kalender-agent/discussions), hvordan det gik. Testplanen står i [mac-test.md](mac-test.md).

Agenten virker på Mac på samme måde som på Windows: den læser Aula hver uge, lægger aftalerne i din kalender og sender en ugemail. Aftalerne lægges i **iCloud** (Kalender på iPhone, iPad og Mac). Er Microsoft Outlook også installeret, bliver du spurgt, med iCloud som forslag. Apple-ID'et, Mac'en er logget ind med, foreslås ved login.

## Det skal du have

- macOS 13 (Ventura) eller nyere. Claude Code kræver det.
- MitID-appen og adgang til Aula som forælder.
- Til iCloud: et Apple-ID med totrinsgodkendelse og iCloud Mail. Se [iCloud-kalender](icloud.md).
- Claude eller ChatGPT, som på Windows (se forsiden).
- En Mac, der er tændt søndag. Sover den kl. 7, kører agenten, når den vågner. Er den slukket, kører den, når du logger ind.

## Installation

1. Åbn **Terminal**: tryk cmd + mellemrum, skriv `Terminal`, og tryk Enter.
2. Kopiér linjen, indsæt den med cmd + V, og tryk Enter:
   ```
   curl -fsSL https://raw.githubusercontent.com/ai-tvang/aula-kalender-agent/main/install.sh | bash
   ```
3. Følg vinduet. Hav MitID-appen klar, og lav en app-specifik adgangskode til iCloud, når du bliver bedt om det.

Undervejs vælger du AI (Claude eller ChatGPT). Agenten installerer selv uv (som henter Python), og Claude Code eller Codex, hvis de mangler. Den finder dine børn, klasser og Aula-grupper, opretter kalenderen "Skole og fritid", laver den første kørsel og sætter en ugentlig kørsel op.

Agenten ligger bagefter i `~/Aula-kalenderagent` (mappen med dit brugernavn > Aula-kalenderagent).

**Opdatering:** kør samme linje igen. Indstillinger og login bevares.

## Daglig brug

Søg på **Aula-agent** i Spotlight (cmd + mellemrum). Genvejene ligger i mappen Programmer > Aula-agent i din brugermappe:

- **Aula-agent kør nu:** kør med det samme.
- **Aula-agent log ind på Aula igen:** når ugemailen siger, at Aula-login er udløbet.
- **Aula-agent log ind på iCloud igen** (eller Outlook): når kalender-login er udløbet.
- **Aula-agent opsætning:** skift AI, nyt skoleår eller nye klasser.
- **Aula-agent åbn mappen:** logs og indstillinger.

Genvejene åbner et Terminal-vindue, som viser, hvad der sker, og venter på Enter til sidst.

## Sådan er Mac-versionen bygget

| | Windows | Mac |
|---|---|---|
| Installation | `install.ps1` og `opsaet.ps1` | `install.sh` og `opsaet.sh` |
| Python | Python 3.14 fra python.org (signeret) | uv henter selv Python 3.14 |
| Login-filer | Krypteret med Windows (DPAPI) | Gemt i nøgleringen (Keychain). Filerne indeholder kun en henvisning |
| Ugentlig kørsel | Opgavestyring, også ved logon og oplåsning | launchd (`~/Library/LaunchAgents/dk.aula-kalender-agent.ugentlig.plist`). Kører ved vækning og login |
| Tekst i billeder | Windows' tekstgenkendelse via PowerShell | Apple Vision (via pyobjc) |
| Genveje | Start-menuen | `~/Applications/Aula-agent/*.command` |
| Besked, når intet kan sendes | Fil på skrivebordet | Fil i agent-mappen og en notifikation |

## Kendte forbehold

- **Nøgleringen kan spørge om lov.** Første gang agenten læser et login i baggrunden, kan macOS spørge, om "python3.14" må bruge nøgleringen. Vælg **Tillad altid**. Det kan ske igen, hvis uv opdaterer Python.
- **Dansk i billeder:** Om Apple Vision kan læse dansk, afhænger af macOS-versionen. Kan den ikke, står det i ugemailen, og æ, ø og å kan blive læst forkert.
- **Codex (ChatGPT):** Codex' sandkasse på Mac afprøves ved opsætningen. Kan den ikke spærre for agent-mappen, bruger agenten ikke Codex.

## Fjern agenten igen

```
launchctl bootout gui/$(id -u)/dk.aula-kalender-agent.ugentlig
rm ~/Library/LaunchAgents/dk.aula-kalender-agent.ugentlig.plist
rm -r ~/Applications/Aula-agent ~/Aula-kalenderagent
```

Login i nøgleringen hedder **aula-kalender-agent** og kan slettes i appen Nøglering (Keychain Access). Træk også adgangen tilbage hos iCloud eller Outlook og AI'en, som beskrevet i [Privatliv og sikkerhed](privatliv.md).
