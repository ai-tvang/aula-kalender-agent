#!/bin/bash
# Installation af Aula-kalenderagenten på Mac med én linje i Terminal:
#   curl -fsSL https://raw.githubusercontent.com/ai-tvang/aula-kalender-agent/main/install.sh | bash
#
# Henter agenten til ~/Aula-kalenderagent og starter opsætningen.
# Findes agenten allerede (den ugentlige kørsel peger på den), opdateres den dér.
# Kører du linjen igen, opdateres agenten. Dine indstillinger og login bevares,
# fordi de ikke findes i ZIP-filen.
#
# Alt ligger i en funktion, der først kaldes til sidst, så en afbrudt hentning ikke kører et halvt script.

hovedprogram() {
    set -u
    # Linjen køres som "curl ... | bash", så scriptets egen indgang er selve scriptet. Svar læses derfor
    # fra terminalen (/dev/tty), når den findes.
    local tty=/dev/stdin
    if { : < /dev/tty; } 2>/dev/null; then tty=/dev/tty; fi
    local repo="ai-tvang/aula-kalender-agent"
    local branch="${AULA_AGENT_BRANCH:-main}"   # kun til test af nye versioner
    # AULA_AGENT_TEST=1: ingen ugentlig kørsel eller genveje, og første kørsel er en tørkørsel.
    local dir="$HOME/Aula-kalenderagent"
    local plist="$HOME/Library/LaunchAgents/dk.aula-kalender-agent.ugentlig.plist"
    if [ -n "${AULA_AGENT_DIR:-}" ]; then
        dir="$AULA_AGENT_DIR"
    elif [ -f "$plist" ]; then
        local wd
        wd="$(/usr/libexec/PlistBuddy -c "Print :WorkingDirectory" "$plist" 2>/dev/null || true)"
        if [ -n "$wd" ] && [ -f "$wd/agent.py" ]; then dir="$wd"; fi
    fi

    echo ""
    echo "Aula-kalenderagent"
    echo "Agenten installeres i $dir"

    if [ "$(uname -s)" != "Darwin" ]; then
        echo "STOP: Denne installation er til Mac. Brug install.ps1 på Windows (se README)."
        return 1
    fi
    case "$dir" in
        *"Mobile Documents"*|*CloudStorage*|*OneDrive*|*Dropbox*)
            echo "STOP: Mappen ligger i iCloud Drive eller en anden sky-mappe. Vælg en mappe uden for, fx med:"
            echo "  AULA_AGENT_DIR=\"\$HOME/Aula-kalenderagent\" og kør linjen igen."
            return 1 ;;
    esac

    local opdatering=0
    [ -f "$dir/config.json" ] && opdatering=1

    # 1. Hent den nyeste version
    local tmp
    tmp="$(mktemp -d)"
    echo "Henter agenten fra GitHub ..."
    if ! curl -fsSL "https://github.com/$repo/archive/refs/heads/$branch.zip" -o "$tmp/agent.zip"; then
        echo "STOP: Kunne ikke hente agenten. Tjek internetforbindelsen og prøv igen."
        rm -rf "$tmp"
        return 1
    fi
    if ! unzip -q "$tmp/agent.zip" -d "$tmp"; then
        echo "STOP: ZIP-filen kunne ikke pakkes ud."
        rm -rf "$tmp"
        return 1
    fi
    local src
    src="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
    if [ -z "$src" ]; then
        echo "STOP: ZIP-filen var tom."
        rm -rf "$tmp"
        return 1
    fi
    mkdir -p "$dir"
    cp -R "$src/." "$dir/"
    rm -rf "$tmp"
    chmod +x "$dir"/*.sh 2>/dev/null || true
    echo "  OK: agenten ligger i $dir"

    # 2. Opsætning (eller kun opdatering)
    if [ "$opdatering" -eq 1 ]; then
        echo ""
        echo "Agenten er opdateret. Dine indstillinger og login er bevaret."
        local svar=""
        read -r -p "Vil du også køre opsætningen igen, fx efter nyt skoleår? [j/N] " svar < "$tty" || true
        case "$svar" in
            j|J|ja|Ja|y|yes) ;;
            *)
                # Hold den ugentlige kørsel og genvejene ajour med den nye version.
                if [ -z "${AULA_AGENT_TEST:-}" ]; then
                    bash "$dir/opsaet.sh" --kun-genveje < "$tty"
                fi
                return 0 ;;
        esac
    fi
    bash "$dir/opsaet.sh" < "$tty"
}

hovedprogram "$@"
