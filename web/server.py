"""Tiny HTTP server: webhook ingest, JSON API and the Founder Approval Dashboard. Standard library only."""
from __future__ import annotations

import json
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from soultied import clock, config, db, events, find, llm, metrics, pipeline, scheduler

STATIC = Path(__file__).resolve().parent / "static"


def state() -> dict:
    scheduler.tick()
    q = db.q("SELECT * FROM queue ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, "
             "CASE stage WHEN 'SEAT' THEN 0 WHEN 'GROW' THEN 1 ELSE 2 END, "
             "CASE WHEN extra LIKE '%\"flag\": true%' THEN 0 ELSE 1 END, id DESC LIMIT 150")
    for item in q:
        item["lint"] = json.loads(item["lint"] or "{}")
        item["extra"] = json.loads(item["extra"] or "{}")
    return {
        "now": clock.iso(clock.now()),
        "queue": q,
        "log": db.q("SELECT * FROM log ORDER BY id DESC LIMIT 150"),
        "signals": db.q("SELECT id, source, community, title, score, moment, route, reason, url FROM signals ORDER BY id DESC LIMIT 40"),
        "funnel": metrics.funnel(),
        "ops": metrics.ops(),
        "places": db.q("SELECT place_id, status, source, plan_mode, created_at, seated_at FROM places ORDER BY created_at DESC"),
        "last_event": (lambda r: json.loads(r["payload"]) if r else None)(db.one("SELECT payload FROM events ORDER BY id DESC LIMIT 1")),
        "jobs_pending": (db.one("SELECT COUNT(*) n FROM jobs WHERE status = 'pending' AND kind != 'sim_event'") or {"n": 0})["n"],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "SoultiedGTM/1.0"

    def log_message(self, *a):  # keep the console quiet
        pass

    def _send(self, code: int, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, default=str, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict | list:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n).decode() or "{}")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/dashboard"):
            return self._send(200, (STATIC / "dashboard.html").read_bytes(), "text/html; charset=utf-8")
        if path.startswith("/static/"):
            f = (STATIC / path[len("/static/"):]).resolve()
            if STATIC in f.parents and f.is_file():
                ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
                if f.suffix == ".svg":
                    ctype = "image/svg+xml"
                return self._send(200, f.read_bytes(), ctype)
            return self._send(404, {"error": "not found"})
        if path == "/api/state":
            return self._send(200, state())
        if path == "/api/outbox":
            ob = pipeline.OUTBOX
            lines = ob.read_text(encoding="utf-8").splitlines() if ob.exists() else []
            return self._send(200, [json.loads(x) for x in lines[-100:]])
        if path == "/health":
            return self._send(200, {"ok": True, "provider": config.LLM_PROVIDER})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            body = self._body()
        except json.JSONDecodeError:
            return self._send(400, {"error": "invalid JSON"})

        if path == "/webhook/events":   # what Soultied would call
            items = body if isinstance(body, list) else [body]
            res = [events.ingest(e) for e in items]
            scheduler.tick()
            return self._send(200, res if isinstance(body, list) else res[0])

        if path == "/api/privacy/forget":     # DPDP / GDPR erasure request
            from soultied import privacy
            return self._send(200, privacy.forget((body.get("user_id") or "").strip()))

        if path == "/api/queue/approve_clean":
            return self._send(200, pipeline.approve_clean())

        if m := re.fullmatch(r"/api/queue/(\d+)/(approve|reject|edit)", path):
            return self._send(200, pipeline.decide(int(m.group(1)), m.group(2), body.get("body")))

        if path == "/api/signals":      # founder pastes a public thread they found
            if not body.get("text") and not body.get("title"):
                return self._send(400, {"error": "paste the post title or text"})
            return self._send(200, find.add_signal("manual_paste", body.get("community") or "r/LongDistance",
                                                   body.get("title", ""), body.get("text", ""), body.get("url", "")))

        if m := re.fullmatch(r"/api/sim/([a-z_]+)(?:/(\d+))?", path):
            from sim import simulator as sim
            act, arg = m.group(1), m.group(2)
            if act == "reset":
                db.reset()
                llm.FAULTS.clear()
                if pipeline.OUTBOX.exists():
                    pipeline.OUTBOX.unlink()
                return self._send(200, {"ok": True})
            if act == "seed":
                return self._send(200, sim.seed())
            if act == "scenario":
                return self._send(200, sim.scenario(int(arg or 1)))
            if act == "advance":
                r = clock.advance_ticking(float(body.get("hours", 6)))
                return self._send(200, {"now": clock.iso(clock.now()), **r})
            if act == "week_two":
                return self._send(200, sim.week_two())
            if act == "find":
                return self._send(200, sim.find_demo())
            if act == "live_find":
                return self._send(200, find.fetch_live())
            if act == "carousel":
                return self._send(200, {"id": find.make_carousel(body.get("theme", "second_seat"))})
            if act == "fault":
                llm.FAULTS.append(body.get("type", "hype"))
                return self._send(200, {"faults": llm.FAULTS})
            if act == "full":
                return self._send(200, sim.full_demo())
        return self._send(404, {"error": "not found"})


def build_static() -> None:
    from soultied import art
    (STATIC / "room.svg").write_text(art.room_svg(s=4, fire_level=4), encoding="utf-8")


def serve(host: str = config.HOST, port: int = config.PORT) -> None:
    db.connect()
    build_static()
    scheduler.run_forever(30)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"\n  Soultied GTM machine · AI: {config.LLM_PROVIDER}\n  Dashboard: http://{host}:{port}/\n"
          f"  Webhook:   POST http://{host}:{port}/webhook/events\n  Ctrl+C to stop.\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")
