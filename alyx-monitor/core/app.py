from flask import Flask, jsonify, render_template
import json
import os
import socket

app = Flask(__name__)

EVE_LOG = "/var/log/suricata/eve.json"
events = []
dns_cache = {}  # IP -> hostname


def load_events():
    """Загрузка последних событий Suricata в память"""
    if not os.path.exists(EVE_LOG):
        return
    with open(EVE_LOG, "r") as f:
        for line in f:
            try:
                data = json.loads(line)
                events.append(data)
            except json.JSONDecodeError:
                continue


def resolve_ip(ip):
    """Пытаемся разрешить IP в имя, с кэшированием"""
    if ip in dns_cache:
        return dns_cache[ip]
    try:
        name = socket.gethostbyaddr(ip)[0]
    except Exception:
        name = ip
    dns_cache[ip] = name
    return name


def parse_topology():
    """Создание топологии с IP как id и именами хостов через резолв"""
    if not os.path.exists(EVE_LOG):
        return {"nodes": [], "links": []}

    nodes = {}
    links = {}

    with open(EVE_LOG, "r") as f:
        for line in f:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            # Берём все события с src_ip и dest_ip
            if "src_ip" in event and "dest_ip" in event:
                src = event["src_ip"]
                dst = event["dest_ip"]
                src_name = resolve_ip(src)
                dst_name = resolve_ip(dst)
                nodes[src] = {"id": src, "name": src_name}
                nodes[dst] = {"id": dst, "name": dst_name}
                key = f"{src}->{dst}"
                if key not in links:
                    links[key] = {"source": src, "target": dst}

    # Возвращаем результат после обработки всего файла
    return {
        "nodes": list(nodes.values()),
        "links": list(links.values())
    }


@app.route("/network_topology")
def network_topology():
    """Возвращает топологию сети с резолвом имен"""
    return jsonify(parse_topology())


@app.route("/topology/view")
def topology_view():
    """HTML визуализация"""
    return render_template("topology.html")


@app.route("/events")
def get_events():
    """Последние 100 событий Suricata"""
    return jsonify(events[-100:])


@app.route("/")
def index():
    return render_template("index.html")


if __name__ == "__main__":
    load_events()
    app.run(host="0.0.0.0", port=8080)
