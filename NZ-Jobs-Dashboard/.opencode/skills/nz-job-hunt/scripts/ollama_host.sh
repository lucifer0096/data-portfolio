#!/usr/bin/env bash
# Detect the Windows host from WSL and point OpenCode's Ollama provider at it.
# Usage:
#   bash ollama_host.sh            # print status and the baseURL
#   bash ollama_host.sh --write    # update ~/.config/opencode/opencode.json
set -euo pipefail

CONFIG="${OPENCODE_CONFIG:-$HOME/.config/opencode/opencode.json}"
HOST_IP="$(ip route show default 2>/dev/null | awk '{print $3}' | head -1)"

if [ -z "${HOST_IP:-}" ]; then
  echo "Could not detect the Windows host IP." >&2
  exit 1
fi

BASE="http://${HOST_IP}:11434/v1"
echo "Windows host: ${HOST_IP}"
echo "Ollama baseURL: ${BASE}"

if curl -s --max-time 4 "http://${HOST_IP}:11434/api/tags" >/dev/null; then
  echo "Ollama is reachable from WSL."
else
  echo "Ollama is NOT reachable yet."
  echo "On Windows (Admin PowerShell):"
  echo '  setx OLLAMA_HOST "0.0.0.0:11434" /M'
  echo '  netsh advfirewall firewall add rule name="Ollama 11434" dir=in action=allow protocol=TCP localport=11434'
  echo "Then restart Ollama."
fi

if [ "${1:-}" = "--write" ]; then
  mkdir -p "$(dirname "$CONFIG")"
  python3 - "$CONFIG" "$BASE" <<'PY'
import json, sys
from pathlib import Path

path = Path(sys.argv[1])
base = sys.argv[2]
data = {}
if path.exists():
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        sys.exit(
            f"{path} is not plain JSON (comments?). Edit it manually and set "
            f"providers.ollama.settings.baseURL to {base}"
        )
data.setdefault("$schema", "https://opencode.ai/config.json")
providers = data.setdefault("providers", {})
providers.setdefault("ollama", {}).setdefault("settings", {})["baseURL"] = base
path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(f"Updated {path}")
PY
fi
