#!/bin/bash
# Opsætning af Aula-kalenderagenten på Mac.
# Kør fra mappen med agenten:
#   bash ./opsaet.sh
# Valgfrit: --tid 07:00 --dag Sunday
# --kun-genveje: opretter kun den ugentlige kørsel og genvejene for denne mappe (fx efter opdatering
#   eller flytning). Springer guiden og første kørsel over.
# --pause: venter på Enter til sidst (bruges af genvejen "Aula-agent opsætning").
# Installeres normalt med én linje (se README), som henter agenten og kører dette script.

tid=""
dag=""
pause=0
kun_genveje=0
while [ $# -gt 0 ]; do
    case "$1" in
        --tid) tid="$2"; shift 2 ;;
        --dag) dag="$2"; shift 2 ;;
        --pause) pause=1; shift ;;
        --kun-genveje) kun_genveje=1; shift ;;
        *) echo "Ukendt valg: $1"; exit 1 ;;
    esac
done

dir="$(cd "$(dirname "$0")" && pwd)"
cd "$dir" || exit 1
# Testtilstand (kun til test af nye versioner): ingen ugentlig kørsel, ingen genveje, og første
# kørsel er en tørkørsel, så intet skrives i kalenderen, og der sendes ingen mail.
test_mode="${AULA_AGENT_TEST:-}"
[ -n "$test_mode" ] && echo "TESTTILSTAND: ingen ugentlig kørsel, ingen genveje, første kørsel er en tørkørsel."

trin() { echo ""; echo "== $1"; }
ok() { echo "  OK: $1"; }
slut() {
    if [ "$pause" -eq 1 ]; then read -r -p "Tryk Enter for at lukke " _; fi
    exit "$1"
}
stop_med() { echo ""; echo "STOP: $1"; slut 1; }
opdater_sti() { export PATH="$HOME/.local/bin:$HOME/.codex/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"; }

[ "$(uname -s)" = "Darwin" ] || stop_med "Dette script er til Mac. Brug opsaet.ps1 på Windows."
opdater_sti

# 1. uv (henter selv Python 3.14 første gang)
trin "Forbereder (uv og Python, kan tage et par minutter første gang)"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    opdater_sti
fi
command -v uv >/dev/null 2>&1 || stop_med "uv kunne ikke installeres. Se https://docs.astral.sh/uv/ og kør scriptet igen."
ok "$(uv --version)"

find_claude() {
    command -v claude 2>/dev/null && return
    for f in "$HOME/.local/bin/claude" /opt/homebrew/bin/claude /usr/local/bin/claude; do
        [ -x "$f" ] && { echo "$f"; return; }
    done
}
find_codex() {
    command -v codex 2>/dev/null && return
    for f in "$HOME/.local/bin/codex" "$HOME/.codex/bin/codex" /opt/homebrew/bin/codex /usr/local/bin/codex; do
        [ -x "$f" ] && { echo "$f"; return; }
    done
}

if [ "$kun_genveje" -eq 0 ]; then
    ai_valg=""
    api_valg=0
    kal_valg=""
    if [ ! -f "$dir/config.json" ]; then
        # 2. AI: spørg altid ved ny installation
        trin "AI (Claude eller ChatGPT)"
        echo "  Agenten bruger en AI til at læse Aula for dig. Hver uge sendes nye opslag og beskeder"
        echo "  fra Aula, også fra andre forældre og om andre børn, til den AI, du vælger."
        echo "  Hvilket abonnement har du?"
        echo "   1. Claude (Pro eller Max): bruger Claude Code. Det koster ikke ekstra."
        echo "      Data: sendes til Anthropic og opbevares i 30 dage. Har du tilladt træning i Claudes"
        echo "      privatlivsindstillinger, bruges det til træning og opbevares op til 5 år."
        echo "   2. ChatGPT (Plus, Pro, Go eller Free): bruger Codex. Det koster ikke ekstra, men der er"
        echo "      forbrugsgrænser. Med Go og Free bruges en mindre model, som overser flere ting."
        echo "      Data: sendes til OpenAI. Det bruges til træning, medmindre du slår 'Gør modellen bedre"
        echo "      for alle' fra (Indstillinger > Datastyring)."
        echo "   3. Ingen af dem: du bruger en API-nøgle og betaler pr. kørsel (ca. 2-10 kr. om måneden)."
        echo "      Data: bruges ikke til træning og slettes efter højst 30 dage."
        standard=1
        if [ -n "$(find_codex)" ] && [ -z "$(find_claude)" ]; then standard=2; fi
        read -r -p "  Vælg 1, 2 eller 3 [$standard] " svar
        svar="${svar:-$standard}"
        if [ "$svar" = "2" ]; then
            ai_valg="chatgpt"
            if [ -n "$(find_codex)" ]; then
                ok "Codex er allerede installeret"
            else
                curl -fsSL https://chatgpt.com/codex/install.sh | CODEX_NON_INTERACTIVE=1 sh
                opdater_sti
            fi
            codex="$(find_codex)"
            if [ -n "$codex" ]; then
                echo ""
                echo "  Log ind i Codex med din ChatGPT-konto én gang. Vælg 'Sign in with ChatGPT', og log ind"
                echo "  i browseren, der åbner. Vinduet fortsætter selv."
                read -r -p "  Tryk Enter for at logge ind " _
                "$codex" login || stop_med "Login i Codex blev ikke gennemført. Kør opsætningen igen."
                echo ""
                echo "  Slå træning fra i ChatGPT: chatgpt.com > Indstillinger > Datastyring > 'Gør modellen bedre for alle'."
                read -r -p "  Tryk Enter, når det er gjort " _
                export AULA_TRAENING_VIST=1
            else
                echo "  Codex kunne ikke installeres. Du kan vælge en API-nøgle i næste trin."
            fi
        elif [ "$svar" = "3" ]; then
            api_valg=1
        else
            ai_valg="claude"
            if [ -n "$(find_claude)" ]; then
                ok "Claude Code er allerede installeret"
            else
                curl -fsSL https://claude.ai/install.sh | bash
                opdater_sti
                claude="$(find_claude)"
                if [ -n "$claude" ]; then
                    ok "Claude Code installeret"
                    echo ""
                    echo "  Nu skal du logge ind i Claude Code én gang:"
                    echo "   1. Svar på de få spørgsmål (Enter er fint), og vælg login med dit Claude-abonnement."
                    echo "   2. Log ind i browseren, der åbner."
                    echo "   3. Når Claude Code er klar, skriv /exit og tryk Enter. Så fortsætter opsætningen."
                    read -r -p "  Tryk Enter for at starte Claude Code " _
                    "$claude"
                    ok "Claude Code er klar"
                else
                    echo "  Claude Code kunne ikke installeres. Du kan bruge en API-nøgle i stedet."
                fi
            fi
        fi

        # 3. Kalender
        trin "Kalender (iCloud eller Outlook)"
        echo "  Hvor skal aftalerne ligge? Begge virker på Mac."
        echo "   1. iCloud: Kalender på iPhone, iPad og Mac. Kræver et Apple-ID med iCloud Mail og en"
        echo "      app-specifik adgangskode fra Apple."
        echo "   2. Outlook: Outlook og Outlook-appen på telefonen. Kræver en personlig konto (Hotmail,"
        echo "      Outlook.com eller Live)."
        svar=""
        while [ "$svar" != "1" ] && [ "$svar" != "2" ]; do
            read -r -p "  Vælg 1 eller 2 " svar || stop_med "Intet svar. Kør opsætningen igen."
        done
        if [ "$svar" = "1" ]; then kal_valg="icloud"; else kal_valg="outlook"; fi
    fi

    # 4. Pakker til agenten
    uv run agent.py --help >/dev/null || stop_med "Kunne ikke hente agentens pakker. Tjek internetforbindelsen og kør scriptet igen."
    ok "pakker hentet"

    # 5. Guiden: MitID, AI og kalender. Børn, klasser og mailadresse findes automatisk.
    args=(opsaet)
    if [ "$api_valg" -eq 1 ]; then args+=(--api); elif [ -n "$ai_valg" ]; then args+=(--ai "$ai_valg"); fi
    [ -n "$kal_valg" ] && args+=(--kalender "$kal_valg")
    uv run agent.py "${args[@]}" || stop_med "Opsætningen blev ikke færdig. Kør scriptet igen; det, der er gemt, bliver genbrugt."

    # 6. Første kørsel (før den ugentlige kørsel sættes op, så de ikke kører samtidig)
    trin "Første kørsel (læser de sidste 30 dage, tager 2-5 minutter)"
    if [ -n "$test_mode" ]; then
        uv run agent.py weekly --days 30 --dry-run
    else
        uv run agent.py weekly --days 30
    fi
    forste=$?
fi

if [ -z "$test_mode" ]; then
    # 7. Ugentlig kørsel og genveje
    trin "Automatisk kørsel og genveje"
    plan_args=(planlaeg)
    [ -n "$dag" ] && plan_args+=(--dag "$dag")
    [ -n "$tid" ] && plan_args+=(--tid "$tid")
    uv run agent.py "${plan_args[@]}" || echo "  Den ugentlige kørsel eller genvejene kunne ikke sættes op. Kør opsætningen igen."
fi

if [ "$kun_genveje" -eq 0 ]; then
    echo ""
    if [ -n "$test_mode" ] && [ "${forste:-1}" -eq 0 ]; then
        echo "Testen er færdig. Intet er skrevet i kalenderen eller sendt. Ugemailen ligger i runs-mappen."
    elif [ "${forste:-1}" -eq 0 ]; then
        echo "Opsætningen er færdig. Tjek din mail og kalenderen 'Skole og fritid'."
    else
        echo "Opsætningen er færdig, men første kørsel gav en fejl. Se ugemailen eller logs/agent.log."
    fi
    [ -z "$test_mode" ] && echo "Senere finder du agenten ved at søge på 'Aula-agent' i Spotlight (cmd + mellemrum)."
fi
slut 0
