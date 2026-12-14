#!/bin/bash
# Uso: chiedi_chiave.sh NOME_VARIABILE "Messaggio"
# Mostra una finestra del Mac in cui incollare il valore e lo salva in .env
# senza stamparlo da nessuna parte.
set -e
cd "$(dirname "$0")"
VAR="$1"; MSG="$2"
VAL=$(osascript -e "text returned of (display dialog \"$MSG\" default answer \"\" with hidden answer with title \"Social FisGeo\" buttons {\"Annulla\", \"Salva\"} default button \"Salva\")" 2>/dev/null) || { echo "Annullato"; exit 1; }
VAL=$(printf '%s' "$VAL" | tr -d '[:space:]')
[ -n "$VAL" ] || { echo "Nessun valore incollato"; exit 1; }
python3 - "$VAR" "$VAL" <<'EOF'
import pathlib, sys
var, val = sys.argv[1], sys.argv[2]
p = pathlib.Path(".env")
lines = [f"{var}={val}" if l.split("=", 1)[0].strip() == var else l for l in p.read_text().splitlines()]
p.write_text("\n".join(lines) + "\n"); p.chmod(0o600)
EOF
echo "$VAR salvato (${#VAL} caratteri)"
