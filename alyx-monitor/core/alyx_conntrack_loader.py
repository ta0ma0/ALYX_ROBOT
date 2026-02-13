#!/usr/bin/env python3
"""
alyx_conntrack_loader.py
Парсер вывода conntrack -L или conntrack -E и загрузчик destination IP в sqlite.

Теперь дедупликация делается по ключевому хешу key_hash = sha256(dst+"|"+src+"|"+proto),
а не по хешу всей raw-строки.
"""

import argparse
import re
import sqlite3
import sys
import os
from datetime import datetime, timezone
import hashlib

DST_RE = re.compile(r'\bdst=([0-9a-fA-F:\.]+)\b')  # IPv4 or IPv6
SRC_RE = re.compile(r'\bsrc=([0-9a-fA-F:\.]+)\b')
PROTO_RE = re.compile(r'\b(proto=([A-Za-z0-9]+)|^(tcp|udp|icmp|sctp|raw|gre))\b', re.IGNORECASE)
# PROTO_RE tries разные варианты: иногда есть "proto=TCP" или строка начинается с "tcp ..."

def get_project_root():
    current_path = os.path.dirname(os.path.realpath(__file__))
    while True:
        if os.path.isfile(os.path.join(current_path, 'README.md')):
            return current_path
        parent = os.path.dirname(current_path)
        if parent == current_path:
            return os.path.dirname(os.path.realpath(__file__))
        current_path = parent

def check_and_create_data_directory(root_path):
    data_path = os.path.join(root_path, 'data')
    if not os.path.exists(data_path):
        os.makedirs(data_path)
        print(f'Directory {data_path} created successfully')
    return data_path

def init_db(conn):
    cur = conn.cursor()
    # если таблицы нет — создаём с key_hash
    cur.execute("""
    CREATE TABLE IF NOT EXISTS connections (
        id INTEGER PRIMARY KEY,
        ts TEXT NOT NULL,
        dst_ip TEXT NOT NULL,
        src_ip TEXT,
        proto TEXT,
        raw TEXT,
        key_hash TEXT NOT NULL
    )
    """)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_key_hash ON connections(key_hash)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_dst_ts ON connections(dst_ip, ts)")
    conn.commit()

def sha256_hex(s: str) -> str:
    # нормализуем вход, чтобы разные None/'' не ломали хеш
    if s is None:
        s = ''
    return hashlib.sha256(s.encode('utf-8', errors='replace')).hexdigest()

def compute_key_hash(dst, src, proto):
    """Хеш строится по сочетанию src + dst + proto."""
    dstn = dst if dst else ''
    srcn = src if src else ''
    proton = proto.lower() if proto else ''
    key = f"{srcn}|{dstn}|{proton}"
    return hashlib.sha256(key.encode('utf-8', errors='replace')).hexdigest()

def parse_line(line):
    line = line.strip()
    if not line:
        return (None, None, None)

    dstm = DST_RE.search(line)
    srcm = SRC_RE.search(line)
    protom = PROTO_RE.search(line)

    # извлечение протокола: если found group 2 (proto=...), используем его, иначе берем group 3 (начало строки)
    proto = None
    if protom:
        if protom.group(2):
            proto = protom.group(2)
        elif protom.group(3):
            proto = protom.group(3)

    dst = dstm.group(1) if dstm else None
    src = srcm.group(1) if srcm else None

    return (dst, src, proto)

def load_files(files, dbpath, batch=500):
    db_dir = os.path.dirname(os.path.abspath(dbpath))
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    conn = sqlite3.connect(dbpath, timeout=30)
    init_db(conn)
    cur = conn.cursor()

    before_changes = conn.total_changes

    inserted = 0
    to_commit = 0
    now_ts = lambda: datetime.utcnow().replace(tzinfo=timezone.utc).isoformat()

    def insert_row(ts, dst, src, proto, raw):
        nonlocal inserted, to_commit
        if not dst:
            # dst обязательно для нашей задачи — пропускаем, если нет
            return
        key_hash = compute_key_hash(dst, src, proto)
        cur.execute(
            "INSERT OR IGNORE INTO connections(ts, dst_ip, src_ip, proto, raw, key_hash) VALUES (?,?,?,?,?,?)",
            (ts, dst, src, proto, raw[:2000], key_hash)
        )
        # если произошла реальная вставка — total_changes увеличится
        # сравним текущее значение total_changes с before_changes + inserted
        if conn.total_changes > before_changes + inserted:
            inserted += 1
        to_commit += 1
        if to_commit >= batch:
            conn.commit()
            to_commit = 0

    for fh in files:
        if fh == '-':
            fin = sys.stdin
            ts_from_filename = None
        else:
            if not os.path.exists(fh):
                print(f"Warning: file not found: {fh}", file=sys.stderr)
                continue
            fin = open(fh, 'r', errors='replace')
            ts_from_filename = None
            base = os.path.basename(fh)
            m = re.search(r'(\d{8}T\d{6}Z)', base)
            if m:
                try:
                    ts_from_filename = datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat()
                except Exception:
                    ts_from_filename = None

        with fin:
            for line in fin:
                dst, src, proto = parse_line(line)
                if not dst:
                    continue
                ts = ts_from_filename if ts_from_filename else now_ts()
                insert_row(ts, dst, src, proto, line)

    if to_commit:
        conn.commit()

    after_changes = conn.total_changes
    actually_inserted = after_changes - before_changes
    conn.close()
    print(f"Inserted {actually_inserted} new unique rows into {dbpath}")
    return actually_inserted

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='*', default=['-'], help="файлы conntrack (use - for stdin).")
    ap.add_argument('--db', default='./data/alyx_traffic.db', help="путь к sqlite db")
    ap.add_argument('--commit-batch', type=int, default=500, help="batch size for commits")
    args = ap.parse_args()

    root_path = get_project_root()
    data_path = check_and_create_data_directory(root_path)
    dbpath = args.db
    if not os.path.isabs(dbpath) and dbpath.startswith('./'):
        dbpath = os.path.join(root_path, dbpath[2:])
    load_files(args.files, dbpath, args.commit_batch)
