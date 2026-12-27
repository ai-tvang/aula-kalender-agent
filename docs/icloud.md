# iCloud-kalender (iPhone, iPad og Mac)

[Tilbage til forsiden](../README.md)

Agenten kan lægge aftalerne i en iCloud-kalender i stedet for Outlook. Så kan de ses i appen Kalender på iPhone, iPad og Mac. Det virker både, når agenten kører på Windows, og når den kører på en Mac.

## Det skal du have

- Et Apple-ID med totrinsgodkendelse (det har de fleste med en iPhone).
- En **app-specifik adgangskode**. Den laves på account.apple.com og bruges kun af agenten. Din normale Apple-adgangskode gemmes ikke.
- **iCloud Mail** til ugemailen, altså en adresse, der slutter på @icloud.com, @me.com eller @mac.com. Har du ikke iCloud Mail, så slå det til på iPhone: Indstillinger > dit navn > iCloud > iCloud Mail.

## Sådan laver du den app-specifikke adgangskode

1. Gå til **account.apple.com** i en browser, og log ind.
2. Vælg **Log ind og sikkerhed** > **App-specifikke adgangskoder**.
3. Lav en ny adgangskode, og kald den fx **Aula-agent**. Den ligner `abcd-efgh-ijkl-mnop`.
4. Indsæt den, når opsætningen beder om den. Den vises ikke, mens du skriver.

Samme adgangskode bruges både til kalenderen og til at sende ugemailen fra din iCloud-mailadresse.

## Vælg iCloud

- **Ny installation:** kalenderen vælges ud fra din computer. Er **iCloud til Windows** installeret (og ikke Outlook), bruges iCloud uden at spørge. På en Mac bruges iCloud, medmindre Outlook også er installeret; så bliver du spurgt med iCloud som forslag. Finder den begge eller ingen af dem på Windows, bliver du spurgt.
- **Skift fra Outlook:** åbn PowerShell i agent-mappen (på Mac: Terminal) og kør
  ```
  uv run --python-preference only-system agent.py opsaet --kalender icloud
  ```
  Aftaler, der allerede ligger i Outlook, bliver liggende dér. Nye aftaler kommer i iCloud.

Kalenderen hedder som standard **Skole og fritid** og oprettes automatisk. På iPhone kan du slå den til og fra under Kalendere nederst i appen Kalender.

## Når login holder op med at virke

En app-specifik adgangskode udløber ikke af sig selv, men den holder op med at virke, hvis du trækker den tilbage eller skifter din Apple-adgangskode. Så står det i ugemailen (eller i en fil på skrivebordet, hvis mailen ikke kan sendes). Lav en ny adgangskode og kør **Aula-agent log ind på iCloud igen** (på Windows i Start-menuen) eller kommandoen `login-kalender`.

## Indstillinger i config.json

| Felt | Forklaring |
|---|---|
| `calendar_provider` | `icloud` for iCloud. Standard er `outlook`. |
| `caldav_username` | Dit Apple-ID (mailadressen). |
| `mail_from` | Din iCloud-mailadresse, som ugemailen sendes fra. Er dit Apple-ID en iCloud-adresse, bruges det. |
| `notify_email` | Hvor ugemailen sendes hen. Standard er dit Apple-ID. Det kan godt være en anden adresse, fx Gmail. |

Adgangskoden står ikke i `config.json`. Den gemmes krypteret i `kalender_login.dat`.

**Andre kalendere med CalDAV** (fx Nextcloud eller Fastmail) virker på samme måde med `calendar_provider` = `caldav`, `caldav_url` = adressen på din CalDAV-server, og `smtp_host`, `smtp_port`, `smtp_username` og `mail_from` til mailserveren. Det er ikke prøvet af på andre end iCloud-formen og en testserver.

## Privatliv

- Aftalerne i kalenderen og ugemailen ligger hos Apple, ligesom dine andre iCloud-aftaler og -mails.
- En app-specifik adgangskode giver adgang til iCloud Mail, Kalender og Kontakter. Agenten bruger den kun til at sende ugemailen, finde navnet på kalenderen **Skole og fritid** blandt dine kalendere, og læse og skrive aftaler i netop den. Andre kalendere, kontakter og mails læser den ikke.
- Træk adgangen tilbage: account.apple.com > Log ind og sikkerhed > App-specifikke adgangskoder > fjern **Aula-agent**. Slet `kalender_login.dat`.
