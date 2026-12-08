# Using local Ollama from WSL (optional)

Ollama is installed on Windows and its models live on `D:\Ollama Models`.
WSL is a separate machine on the network, so `localhost:11434` inside WSL does
not reach Ollama on Windows. Two things are needed:

1. Ollama must listen on all interfaces (not just `127.0.0.1`).
2. Windows Firewall must allow inbound TCP 11434.

## 1. Make Ollama listen on all interfaces (Windows)

Open PowerShell **as Administrator**:

```powershell
setx OLLAMA_HOST "0.0.0.0:11434" /M
```

Then quit Ollama from the system tray and start it again (or reboot). Verify:

```powershell
curl http://127.0.0.1:11434/api/tags
```

## 2. Allow the port (Windows, Administrator)

```powershell
netsh advfirewall firewall add rule name="Ollama 11434" dir=in action=allow protocol=TCP localport=11434
```

## 3. Point OpenCode at the Windows host from WSL

Find the host IP:

```bash
ip route show default | awk '{print $3}'
```

That prints something like `172.24.16.1`. Add it to `~/.config/opencode/opencode.json`:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "ollama": {
      "settings": {
        "baseURL": "http://172.24.16.1:11434/v1"
      }
    }
  }
}
```

Test from WSL:

```bash
curl http://172.24.16.1:11434/api/tags
```

If the IP changes after a reboot, update `baseURL`. The helper below rewrites it
automatically:

```bash
bash scripts/ollama_host.sh --write
```

Then in OpenCode run `/models` and pick an `ollama/...` model.

## Model choices on this machine

Hardware: 15 GB RAM, 8-core i7-10610U, no GPU. CPU inference only.

| Model | Size | Verdict |
| --- | --- | --- |
| `gemma4:e4b` | ~4B | Fastest usable option |
| `deepseek-r1:latest` | ~7-8B | Usable but slow (~5-10 tok/s) |
| `gemma4:26b` | ~26B | Too heavy for 15 GB; expect swapping and very slow output |

For this job-hunt workflow the free hosted model is usually better: the scripts
do the heavy work, and the model only writes short narrative. Use Ollama as a
fallback when offline or rate-limited, not as the default.

## Troubleshooting

- `curl` times out: Ollama is not running, or still bound to `127.0.0.1`.
- Connection refused from WSL but works on Windows: firewall rule missing.
- OpenCode shows no Ollama models: `/api/tags` unreachable, or the model does not
  report the `completion` capability.
- Very slow first token: the model is loading from disk; subsequent calls are
  faster but still CPU-bound.
