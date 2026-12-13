"""Audit only operation metadata. Origin is a display hint, never an authorization claim."""
from __future__ import annotations

import sqlite3
from contextvars import ContextVar

from starlette.datastructures import Headers

origin = ContextVar("operation_origin", default="unknown")


class OriginMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        name = headers.get("x-gochamazevox-client")
        if name not in ("MCP", "CLI"):
            name = "GUI" if "sec-fetch-site" in headers or "origin" in headers else "unknown"
        token = origin.set(name)
        try:
            await self.app(scope, receive, send)
        finally:
            origin.reset(token)


def install(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE generation_requests (
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL, signature TEXT NOT NULL,
        result_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE activity (
        seq INTEGER PRIMARY KEY, at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
        project_id TEXT, origin TEXT NOT NULL, action TEXT NOT NULL, target_id TEXT,
        line_id TEXT, request_id TEXT, result TEXT NOT NULL DEFAULT 'done',
        details TEXT NOT NULL DEFAULT '{}')""")
    conn.execute("CREATE INDEX activity_project ON activity(project_id, seq)")
    conn.execute("CREATE INDEX activity_target ON activity(target_id, seq)")
    # Source and result stay with the job even when the worker completes after a restart.
    conn.execute("""CREATE TRIGGER track_enqueue AFTER INSERT ON generation_jobs WHEN NEW.kind='line'
        BEGIN
        INSERT INTO activity(project_id,origin,action,target_id,line_id,request_id,result,details)
        VALUES(NEW.project_id,gv_origin(),'generate',NEW.id,NEW.line_id,
        json_extract(NEW.options_json,'$.request_id'),NEW.status,json_object('count',NEW.requested_count));
        END""")
    conn.execute("""CREATE TRIGGER track_job AFTER UPDATE OF status ON generation_jobs
        WHEN NEW.kind='line' AND NEW.status<>OLD.status AND NEW.status IN ('failed','done','canceled','queued','paused')
        BEGIN
        INSERT INTO activity(project_id,origin,action,target_id,line_id,request_id,result,details)
        VALUES(NEW.project_id, CASE WHEN gv_origin()<>'unknown' THEN gv_origin() ELSE
        COALESCE((SELECT origin FROM activity WHERE target_id=NEW.id ORDER BY seq DESC LIMIT 1),'unknown') END,
        CASE WHEN NEW.status='queued' AND OLD.status='failed' THEN 'retry'
             WHEN NEW.status='queued' THEN 'resume' ELSE 'job' END,NEW.id,NEW.line_id,
        json_extract(NEW.options_json,'$.request_id'),NEW.status,
        json_object('count',NEW.done_count,'error',NEW.error_code)); END""")
    conn.execute("""CREATE TRIGGER track_adopt AFTER UPDATE OF adopted_take_id ON lines
        WHEN NEW.adopted_take_id IS NOT OLD.adopted_take_id BEGIN
        INSERT INTO activity(project_id,origin,action,target_id,line_id,details)
        VALUES(NEW.project_id,gv_origin(),'adopt',NEW.id,NEW.id,
        json_object('before',OLD.adopted_take_id,'after',NEW.adopted_take_id,
        'before_no',(SELECT take_no FROM takes WHERE id=OLD.adopted_take_id),
        'after_no',(SELECT take_no FROM takes WHERE id=NEW.adopted_take_id))); END""")
    conn.execute("""CREATE TRIGGER track_take AFTER UPDATE OF rating,rejected ON takes
        WHEN NEW.rating IS NOT OLD.rating OR NEW.rejected<>OLD.rejected BEGIN
        INSERT INTO activity(project_id,origin,action,target_id,line_id,details)
        VALUES((SELECT project_id FROM lines WHERE id=NEW.line_id),gv_origin(),'take',NEW.id,NEW.line_id,
        json_object('before',OLD.rating,'after',NEW.rating,'rejected',NEW.rejected,'was_rejected',OLD.rejected)); END""")
    fields = ("text", "reading", "speaker", "style_caption", "voice_caption", "seed", "speed",
              "ref_set_name", "generate", "dict_enabled", "dict_on_reading", "cfg_override_json")
    test = " OR ".join(f"NEW.{f} IS NOT OLD.{f}" for f in fields)
    keys = ",".join(f"'{f}',NEW.{f} IS NOT OLD.{f}" for f in fields)
    conn.execute(f"""CREATE TRIGGER track_edit AFTER UPDATE ON lines WHEN {test} BEGIN
        INSERT INTO activity(project_id,origin,action,target_id,line_id,details)
        VALUES(NEW.project_id,gv_origin(),'edit',NEW.id,NEW.id,json_object({keys})); END""")
    conn.execute("""CREATE TRIGGER track_source_change AFTER UPDATE ON sources BEGIN
        INSERT INTO activity(project_id,origin,action,target_id)
        VALUES(NEW.project_id,gv_origin(),CASE WHEN NEW.last_imported_at IS NOT OLD.last_imported_at
        THEN 'import' ELSE 'source' END,NEW.id); END""")
    # A shared dictionary can belong to several projects. Show one event in each relevant history.
    conn.execute("""CREATE TRIGGER track_entry AFTER INSERT ON dictionary_entries BEGIN
        INSERT INTO activity(project_id,origin,action,target_id)
        SELECT DISTINCT p.id,gv_origin(),'entry',NEW.id FROM projects p
        JOIN dictionaries d ON d.id=NEW.dictionary_id WHERE p.deleted_at IS NULL AND (
            (d.kind='project' AND d.owner_id=p.id) OR
            EXISTS(SELECT 1 FROM project_dictionaries pd WHERE pd.project_id=p.id AND pd.dictionary_id=d.id) OR
            (d.kind='character' AND EXISTS(SELECT 1 FROM lines l JOIN characters c ON c.id=d.owner_id
                WHERE l.deleted_at IS NULL AND l.project_id=p.id AND TRIM(l.speaker)=TRIM(c.display_name))));
        END""")
    for table, action, project, line in (
        ("projects", "project", "NEW.id", "NULL"), ("sources", "source", "NEW.project_id", "NULL"),
        ("lines", "add", "NEW.project_id", "NEW.id"),
    ):
        conn.execute(f"""CREATE TRIGGER track_{action} AFTER INSERT ON {table} BEGIN
            INSERT INTO activity(project_id,origin,action,target_id,line_id)
            VALUES({project},gv_origin(),'{action}',NEW.id,{line}); END""")
