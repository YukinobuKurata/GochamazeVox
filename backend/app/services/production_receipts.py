"""Completion metadata, never a persisted approval. Call record inside BEGIN IMMEDIATE."""

import hashlib
import json


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def lookup(conn, action, key):
    row = conn.execute(
        "SELECT details FROM activity WHERE action=? AND target_id=?", (action, key)
    ).fetchone()
    return json.loads(row[0]) if row else None


def record(conn, action, key, details, pid=None):
    conn.execute(
        "INSERT INTO activity(project_id,origin,action,target_id,request_id,details) "
        "VALUES (?,gv_origin(),?,?,?,?)",
        (pid, action, key, key, json.dumps({"version": 1, **details})),
    )


def setup_seq(conn):
    return conn.execute("SELECT MAX(seq) FROM activity WHERE action='production_setup'").fetchone()[
        0
    ]


def csv_state(conn, pid):
    return digest(
        [
            list(r)
            for r in conn.execute("SELECT * FROM lines WHERE project_id=? ORDER BY id", (pid,))
        ]
    )
