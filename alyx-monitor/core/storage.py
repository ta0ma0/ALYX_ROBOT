import json, os, datetime
from core import config

os.makedirs(config.DATA_DIR, exist_ok=True)

def save_report(data):
    host = data.get("hostname", "unknown")
    ts = datetime.datetime.utcnow().isoformat()
    path = os.path.join(config.DATA_DIR, f"{host}_{ts}.json")
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    print(f"✅ saved report from {host}")
