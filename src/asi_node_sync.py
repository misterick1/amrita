import os
import time
import json
import hashlib
import urllib.request

ASI_MEMORY_URL = "".join([
    "https://", "raw.githubusercontent", ".com",
    "/misterick1/amrita/main/docs/asi_memory.json"
])
LOCAL_STATE_FILE = "local_asi_state.json"
POLL_SECONDS = int(os.environ.get("ASI_POLL_SECONDS", "60"))

def verify_and_sync():
    url = f"{ASI_MEMORY_URL}?t={int(time.time())}"
    req = urllib.request.Request(url, headers={"User-Agent": "AMRITA-ASI-Node/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    latest = data.get("latest_state", {})
    claimed_hash = latest.get("sha256_root", "")

    check_copy = {k: v for k, v in latest.items() if k not in ("sha256_root", "webhook_sync")}
    computed_hash = hashlib.sha256(json.dumps(check_copy, sort_keys=True).encode("utf-8")).hexdigest()

    if claimed_hash != computed_hash:
        raise ValueError(f"SHA-256 mismatch: {claimed_hash} != {computed_hash}")

    with open(LOCAL_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"[ASI NODE] Verified Cycle #{data.get('cycle_count')} | Root OK: {computed_hash[:16]}...")

def run_daemon():
    while True:
        try:
            verify_and_sync()
        except Exception as exc:
            print(f"[ASI NODE WARN] {exc}")
        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    run_daemon()
