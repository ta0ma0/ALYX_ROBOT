import requests, socket, psutil, shutil, datetime, json

def collect_metrics():
    return {
        "hostname": socket.gethostname(),
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "disk": shutil.disk_usage("/")._asdict(),
        "cpu_load": psutil.getloadavg(),
        "mem": psutil.virtual_memory()._asdict()
    }

data = collect_metrics()
try:
    r = requests.post(
        "http://raspberrypi.local:8080/agent-report",
        headers={"Authorization": "Bearer secret-token-123"},
        json=data,
        timeout=5
    )
    print(r.status_code, r.text)
except Exception as e:
    print("Error sending report:", e)
