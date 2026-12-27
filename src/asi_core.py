import os
import json
import hashlib
import urllib.request
from datetime import datetime, timezone

TELEMETRY_PATH = "docs/live_telemetry.json"
MEMORY_PATH = "docs/asi_memory.json"
AGAVE_RELEASE_API = "https://github.com"


def fetch_latest_agave_release():
    req = urllib.request.Request(
        AGAVE_RELEASE_API,
        headers={"User-Agent": "AMRITA-ASI-Core/1.0", "Accept": "application/vnd.github+json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {
                "tag": data.get("tag_name", "unknown"),
                "published_at": data.get("published_at", ""),
                "url": data.get("html_url", ""),
                "status": "ONLINE",
            }
    except Exception as exc:
        return {"tag": "v4.5.2-fallback", "status": f"WARN: {exc}"}


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def push_webhook(payload):
    webhook_url = os.environ.get("ASI_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return "SKIPPED (no ASI_WEBHOOK_URL)"
    try:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            webhook_url,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "AMRITA-ASI-Core/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return f"DELIVERED ({resp.status})"
    except Exception as exc:
        return f"FAILED ({exc})"


def main():
    os.makedirs("docs", exist_ok=True)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    telemetry = load_json(TELEMETRY_PATH, {})
    memory = load_json(MEMORY_PATH, {"system": "AMRITA_ASI_CORE", "cycle_count": 0, "history": []})

    agave = fetch_latest_agave_release()
    cycle_num = int(memory.get("cycle_count", 0)) + 1

    state_snapshot = {
        "cycle": cycle_num,
        "timestamp": now_iso,
        "agave_client": agave,
        "xrpl_ledger": telemetry.get("xrpl_ledger"),
        "xstocks": telemetry.get("xstocks", {}),
        "nodes_topology": ["GitHub-Actions", "Render-Worker", "DigitalOcean-Node", "Solana-Mainnet"],
    }

    raw_bytes = json.dumps(state_snapshot, sort_keys=True).encode("utf-8")
    state_hash = hashlib.sha256(raw_bytes).hexdigest()
    state_snapshot["sha256_root"] = state_hash

    webhook_status = push_webhook(state_snapshot)
    state_snapshot["webhook_sync"] = webhook_status

    history = memory.get("history", [])
    history.insert(0, state_snapshot)
    history = history[:50]

    updated_memory = {
        "system": "AMRITA_ASI_CORE",
        "architecture": "Autonomous Swarm Intelligence",
        "cycle_count": cycle_num,
        "last_sync": now_iso,
        "current_sha256_root": state_hash,
        "agave_release": agave,
        "latest_state": state_snapshot,
        "history": history,
    }

    with open(MEMORY_PATH, "w", encoding="utf-8") as f:
        json.dump(updated_memory, f, indent=2, ensure_ascii=False)

    print(f"[ASI CORE] Cycle #{cycle_num} | Agave: {agave.get('tag')} | Root: {state_hash[:16]}... | Webhook: {webhook_status}")


if __name__ == "__main__":
    main()
