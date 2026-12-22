import os
import re
import socket
import sqlite3
from contextlib import contextmanager

from flask import Flask, jsonify, request, g

DB_PATH = os.environ.get("DB_PATH", "/data/reservations.db")
CONTAINER_ID = socket.gethostname()  # di Docker, hostname = Container ID (12 char)

app = Flask(__name__)

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STATUSES = ("Booked", "Checked-In", "Selesai", "Dibatalkan")

SEED_ROOMS = [
    ("Ruang Rapat A", "Ruang Rapat", 10),
    ("Ruang Rapat B", "Ruang Rapat", 6),
    ("Ruang Diskusi 1", "Ruang Diskusi", 8),
    ("Studio Multimedia", "Studio", 12),
    ("Studio Podcast", "Studio", 4),
    ("Studio Musik", "Studio", 8),
]


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """CREATE TABLE IF NOT EXISTS rooms (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   name TEXT NOT NULL UNIQUE,
                   type TEXT NOT NULL,
                   capacity INTEGER NOT NULL)"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS reservations (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   room_id INTEGER NOT NULL REFERENCES rooms(id),
                   borrower TEXT NOT NULL,
                   nim TEXT NOT NULL,
                   purpose TEXT NOT NULL DEFAULT '',
                   date TEXT NOT NULL,
                   start_time TEXT NOT NULL,
                   end_time TEXT NOT NULL,
                   status TEXT NOT NULL DEFAULT 'Booked')"""
        )
        for r in SEED_ROOMS:
            conn.execute(
                "INSERT OR IGNORE INTO rooms(name,type,capacity) VALUES (?,?,?)", r
            )
        conn.execute("COMMIT")
    finally:
        conn.close()


@contextmanager
def write_tx():
    """Transaksi tulis eksklusif: mencegah double booking antar-replika."""
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@app.after_request
def add_headers(resp):
    resp.headers["X-Container-ID"] = CONTAINER_ID
    return resp


class ApiError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


@app.errorhandler(ApiError)
def handle_api_error(e):
    return jsonify(error=e.message, container_id=CONTAINER_ID), e.status


@app.errorhandler(404)
def not_found(_e):
    return jsonify(error="Endpoint tidak ditemukan", container_id=CONTAINER_ID), 404


@app.errorhandler(405)
def bad_method(_e):
    return jsonify(error="Method tidak diizinkan", container_id=CONTAINER_ID), 405


def ok(data, status=200):
    return jsonify(data=data, container_id=CONTAINER_ID), status


def validate(body, partial=False):
    if not isinstance(body, dict):
        raise ApiError("Body harus berupa JSON object")
    out = {}
    required = ["room_id", "borrower", "nim", "date", "start_time", "end_time"]
    if not partial:
        missing = [k for k in required if body.get(k) in (None, "")]
        if missing:
            raise ApiError("Field wajib diisi: " + ", ".join(missing))
    if "room_id" in body:
        if not isinstance(body["room_id"], int) or isinstance(body["room_id"], bool):
            raise ApiError("room_id harus berupa angka")
        out["room_id"] = body["room_id"]
    for k in ("borrower", "nim", "purpose"):
        if k in body:
            v = body[k]
            if not isinstance(v, str) or (k != "purpose" and not v.strip()):
                raise ApiError(f"{k} tidak valid")
            out[k] = v.strip()
    if "date" in body:
        if not isinstance(body["date"], str) or not DATE_RE.match(body["date"]):
            raise ApiError("date harus berformat YYYY-MM-DD")
        out["date"] = body["date"]
    for k in ("start_time", "end_time"):
        if k in body:
            if not isinstance(body[k], str) or not TIME_RE.match(body[k]):
                raise ApiError(f"{k} harus berformat HH:MM (00:00-23:59)")
            out[k] = body[k]
    if "status" in body:
        if body["status"] not in STATUSES:
            raise ApiError("status harus salah satu dari: " + ", ".join(STATUSES))
        out["status"] = body["status"]
    return out


def check_rules(conn, data, exclude_id=None):
    room = conn.execute("SELECT * FROM rooms WHERE id=?", (data["room_id"],)).fetchone()
    if room is None:
        raise ApiError("Ruangan tidak ditemukan", 404)
    if data["start_time"] >= data["end_time"]:
        raise ApiError("start_time harus lebih awal dari end_time")
    if data.get("status", "Booked") == "Dibatalkan":
        return  # reservasi batal tidak memakai slot
    clash = conn.execute(
        """SELECT id, start_time, end_time FROM reservations
           WHERE room_id=? AND date=? AND status!='Dibatalkan'
             AND id!=? AND start_time<? AND end_time>?""",
        (data["room_id"], data["date"], exclude_id or -1,
         data["end_time"], data["start_time"]),
    ).fetchone()
    if clash:
        raise ApiError(
            f"Jadwal bentrok dengan reservasi #{clash['id']} "
            f"({clash['start_time']}-{clash['end_time']})",
            409,
        )


RES_SQL = """SELECT r.*, rm.name AS room_name FROM reservations r
             JOIN rooms rm ON rm.id = r.room_id"""


@app.get("/health")
def health():
    try:
        db().execute("SELECT 1").fetchone()
    except sqlite3.Error as e:
        return jsonify(status="unhealthy", error=str(e), container_id=CONTAINER_ID), 503
    return jsonify(status="ok", container_id=CONTAINER_ID), 200


@app.get("/rooms")
def list_rooms():
    rows = db().execute("SELECT * FROM rooms ORDER BY id").fetchall()
    return ok([dict(r) for r in rows])


@app.get("/reservations")
def list_reservations():
    sql, args, cond = RES_SQL, [], []
    for key, col in (("room_id", "r.room_id"), ("date", "r.date"), ("status", "r.status")):
        if request.args.get(key):
            cond.append(f"{col}=?")
            args.append(request.args[key])
    if cond:
        sql += " WHERE " + " AND ".join(cond)
    sql += " ORDER BY r.date, r.start_time, r.id"
    return ok([dict(r) for r in db().execute(sql, args).fetchall()])


@app.get("/reservations/<int:rid>")
def get_reservation(rid):
    row = db().execute(RES_SQL + " WHERE r.id=?", (rid,)).fetchone()
    if row is None:
        raise ApiError("Reservasi tidak ditemukan", 404)
    return ok(dict(row))


@app.post("/reservations")
def create_reservation():
    data = validate(request.get_json(silent=True))
    data.setdefault("purpose", "")
    data["status"] = "Booked"
    with write_tx() as conn:
        check_rules(conn, data)
        cur = conn.execute(
            """INSERT INTO reservations(room_id,borrower,nim,purpose,date,start_time,end_time,status)
               VALUES (:room_id,:borrower,:nim,:purpose,:date,:start_time,:end_time,:status)""",
            data,
        )
        row = conn.execute(RES_SQL + " WHERE r.id=?", (cur.lastrowid,)).fetchone()
    return ok(dict(row), 201)


@app.put("/reservations/<int:rid>")
def update_reservation(rid):
    changes = validate(request.get_json(silent=True), partial=True)
    if not changes:
        raise ApiError("Tidak ada field yang diubah")
    with write_tx() as conn:
        cur = conn.execute("SELECT * FROM reservations WHERE id=?", (rid,)).fetchone()
        if cur is None:
            raise ApiError("Reservasi tidak ditemukan", 404)
        merged = {**dict(cur), **changes}
        check_rules(conn, merged, exclude_id=rid)
        conn.execute(
            """UPDATE reservations SET room_id=:room_id, borrower=:borrower, nim=:nim,
               purpose=:purpose, date=:date, start_time=:start_time,
               end_time=:end_time, status=:status WHERE id=:id""",
            merged,
        )
        row = conn.execute(RES_SQL + " WHERE r.id=?", (rid,)).fetchone()
    return ok(dict(row))


@app.delete("/reservations/<int:rid>")
def delete_reservation(rid):
    with write_tx() as conn:
        n = conn.execute("DELETE FROM reservations WHERE id=?", (rid,)).rowcount
    if n == 0:
        raise ApiError("Reservasi tidak ditemukan", 404)
    return ok({"deleted": rid})


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
