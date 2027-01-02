#!/bin/bash
# Kører en eller flere af agentens kommandoer på Mac og holder vinduet åbent bagefter.
# Bruges af genvejene i ~/Applications/Aula-agent, fx:
#   bash ./koer.sh login-aula weekly

cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:$HOME/.codex/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

fejl=0
for kommando in "$@"; do
    case "$kommando" in
        weekly) titel="Læser Aula og opdaterer kalenderen" ;;
        login-aula) titel="Nyt MitID-login til Aula. Godkend i MitID-appen." ;;
        login-outlook) titel="Nyt Outlook-login" ;;
        login-kalender) titel="Nyt login til kalenderen" ;;
        *) titel="$kommando" ;;
    esac
    echo
    echo "== $titel"
    if ! uv run agent.py "$kommando"; then
        fejl=1
        break
    fi
done
echo
if [ "$fejl" -ne 0 ]; then
    echo "Noget gik galt. Se teksten ovenfor eller logs/agent.log."
else
    echo "Færdig."
fi
read -r -p "Tryk Enter for at lukke " _
