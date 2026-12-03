"""Giả lập tín hiệu SCADA — dữ liệu lưu trong signals.json.

Chạy:  python app.py            (mặc định http://localhost:5050)
       python app.py --port 8080

API:
  GET    /api/signals                  danh sách (lọc: ?q=...&status=0|1)
  GET    /api/signals/<scadaid>        một tín hiệu
  POST   /api/signals                  thêm   {"SCADAID","TenThietBi","STATUS"}
  PUT    /api/signals/<scadaid>        sửa    {"TenThietBi"?, "STATUS"?, "SCADAID"?}
  POST   /api/signals/<scadaid>/toggle đảo trạng thái 0<->1
  DELETE /api/signals/<scadaid>        xoá
"""
import argparse
import json
import os
import threading
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE, "signals.json")
LOCK = threading.Lock()

app = Flask(__name__, static_folder=None)
app.json.ensure_ascii = False  # trả tiếng Việt nguyên dạng
app.json.sort_keys = False


def now():
    return datetime.now().isoformat(timespec="seconds")


def load():
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save(rows):
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)


def find(rows, sid):
    for i, r in enumerate(rows):
        if r["SCADAID"] == sid:
            return i
    return -1


def err(msg, code=400):
    return jsonify({"error": msg}), code


def parse_status(v):
    if v in (0, 1, "0", "1"):  # True/False cũng khớp 1/0
        return int(v)
    raise ValueError("STATUS phải là 0 hoặc 1")


@app.after_request
def cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,DELETE,OPTIONS"
    return resp


@app.route("/")
def index():
    return send_from_directory(BASE, "index.html")


@app.route("/api/signals", methods=["GET"])
def list_signals():
    q = (request.args.get("q") or "").strip().lower()
    st = request.args.get("status")
    with LOCK:
        rows = load()
    if q:
        rows = [r for r in rows if q in r["SCADAID"].lower() or q in r["TenThietBi"].lower()]
    if st in ("0", "1"):
        rows = [r for r in rows if r["STATUS"] == int(st)]
    return jsonify({"count": len(rows), "time": now(), "data": rows})


@app.route("/api/signals/<path:sid>", methods=["GET"])
def get_signal(sid):
    with LOCK:
        rows = load()
    i = find(rows, sid)
    return jsonify(rows[i]) if i >= 0 else err("Không tìm thấy " + sid, 404)


@app.route("/api/signals", methods=["POST"])
def create_signal():
    b = request.get_json(silent=True) or {}
    sid = str(b.get("SCADAID", "")).strip()
    name = str(b.get("TenThietBi", "")).strip()
    if not sid or not name:
        return err("Thiếu SCADAID hoặc TenThietBi")
    try:
        status = parse_status(b.get("STATUS", 0))
    except ValueError as e:
        return err(str(e))
    with LOCK:
        rows = load()
        if find(rows, sid) >= 0:
            return err("SCADAID đã tồn tại: " + sid, 409)
        row = {"SCADAID": sid, "TenThietBi": name, "STATUS": status, "CapNhatLuc": now()}
        rows.append(row)
        save(rows)
    return jsonify(row), 201


@app.route("/api/signals/<path:sid>", methods=["PUT"])
def update_signal(sid):
    b = request.get_json(silent=True) or {}
    with LOCK:
        rows = load()
        i = find(rows, sid)
        if i < 0:
            return err("Không tìm thấy " + sid, 404)
        row = rows[i]
        if "SCADAID" in b:
            new_id = str(b["SCADAID"]).strip()
            if not new_id:
                return err("SCADAID không được rỗng")
            if new_id != sid and find(rows, new_id) >= 0:
                return err("SCADAID đã tồn tại: " + new_id, 409)
            row["SCADAID"] = new_id
        if "TenThietBi" in b:
            name = str(b["TenThietBi"]).strip()
            if not name:
                return err("TenThietBi không được rỗng")
            row["TenThietBi"] = name
        if "STATUS" in b:
            try:
                row["STATUS"] = parse_status(b["STATUS"])
            except ValueError as e:
                return err(str(e))
        row["CapNhatLuc"] = now()
        save(rows)
    return jsonify(row)


@app.route("/api/signals/<path:sid>/toggle", methods=["POST"])
def toggle_signal(sid):
    with LOCK:
        rows = load()
        i = find(rows, sid)
        if i < 0:
            return err("Không tìm thấy " + sid, 404)
        rows[i]["STATUS"] = 1 - rows[i]["STATUS"]
        rows[i]["CapNhatLuc"] = now()
        save(rows)
        row = rows[i]
    return jsonify(row)


@app.route("/api/signals/<path:sid>", methods=["DELETE"])
def delete_signal(sid):
    with LOCK:
        rows = load()
        i = find(rows, sid)
        if i < 0:
            return err("Không tìm thấy " + sid, 404)
        row = rows.pop(i)
        save(rows)
    return jsonify({"deleted": row["SCADAID"]})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=5050)
    a = ap.parse_args()
    app.run(host=a.host, port=a.port, debug=False, threaded=True)
