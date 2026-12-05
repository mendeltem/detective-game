#!/usr/bin/env python3
"""Local server of the detective game. Standard library only.

It keeps the case (and so the solution) on this side; the browser only gets the map,
the names and what the player has earned. Start with ./run.sh, then open the printed address.
"""
import json
import os
import random
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "game"))
from engine import Game, KeywordClassifier, LLMClassifier, UNKNOWN  # noqa: E402

CONFIG = {"port": 8777, "llm_url": "http://127.0.0.1:11434/v1", "llm_model": "qwen3.5:9b", "llm_key": "", "llm_extra": {}, "case": "case01"}
cfg_file = os.path.join(ROOT, "config.json")
if os.path.exists(cfg_file):
    CONFIG.update(json.load(open(cfg_file, encoding="utf-8")))
for key in CONFIG:
    env = os.environ.get("DETECTIVE_" + key.upper())
    if env:
        CONFIG[key] = int(env) if key == "port" else json.loads(env) if key == "llm_extra" else env

LOCK = threading.Lock()
STATE = {}


def llm_reachable():
    if not CONFIG["llm_url"] or CONFIG["llm_url"] == "off":
        return False
    try:
        req = urllib.request.Request(CONFIG["llm_url"].rstrip("/") + "/models",
                                     headers={"Authorization": "Bearer " + CONFIG["llm_key"]})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=3) as r:
            return r.status == 200
    except Exception:
        return False


def case_ids():
    base = os.path.join(ROOT, "cases")
    return sorted(d for d in os.listdir(base)
                  if os.path.exists(os.path.join(base, d, "case.json")) and os.path.exists(os.path.join(base, d, "world", "world.json")))


def start(case_id):
    if case_id not in case_ids():
        case_id = case_ids()[0]
    base = os.path.join(ROOT, "cases", case_id)
    case = json.load(open(os.path.join(base, "case.json"), encoding="utf-8"))
    world = json.load(open(os.path.join(base, "world", "world.json"), encoding="utf-8"))
    ok = llm_reachable()
    clf = LLMClassifier(CONFIG["llm_url"], CONFIG["llm_model"], CONFIG["llm_key"], extra=CONFIG["llm_extra"]) if ok else KeywordClassifier()
    STATE.update(case=case, world=world, game=Game(case, clf), llm=ok, case_id=case_id)
    return public_state()


def notes():
    g = STATE["game"]
    return [{"id": c, "text": g.clues[c]["text"]} for c in g.held]


def new_notes(ids):
    g = STATE["game"]
    return [{"id": c, "text": g.clues[c]["text"]} for c in ids]


def public_state():
    case, world = STATE["case"], dict(STATE["world"])
    world["objects"] = [{k: o[k] for k in ("id", "name", "area", "x", "y")} for o in world["objects"]]   # no clue ids
    suspects = [s["person"] for s in case["suspects"]]
    people = [{"id": p["id"], "name": p["name"], "role": p["role"], "suspect": p["id"] in suspects, "short": p.get("short")}
              for p in case["people"] if p["id"] in case.get("dialog", {})]
    random.shuffle(people)                # the order of the choices must not give the culprit away
    return {
        "case_id": STATE["case_id"], "cases": case_ids(), "title": case["title"], "intro": case["intro"], "world": world,
        "people": people,
        "options": {k: random.sample(v, len(v)) for k, v in case["options"].items()}, "notes": notes(),
        "llm": {"ok": STATE["llm"], "model": CONFIG["llm_model"] if STATE["llm"] else None},
    }


def handle(path, body):
    g, case = STATE.get("game"), STATE.get("case")
    if path == "/api/start":
        return start(body.get("case") or CONFIG["case"])
    if g is None:
        start(CONFIG["case"])
        g, case = STATE["game"], STATE["case"]
    if path == "/api/examine":
        oid = body.get("object")
        if oid in g.objects():
            text, new = g.examine(oid)
            return {"text": text, "new": new_notes(new)}
        return {"text": "Nichts Besonderes.", "new": []}
    person = body.get("person")
    if path in ("/api/talk", "/api/topics", "/api/ask", "/api/ask_topic", "/api/present") and person not in case["dialog"]:
        return {"error": "unknown person"}
    if path == "/api/talk":
        return {"say": case["dialog"][person].get("intro", "…")}
    if path == "/api/topics":
        return {"topics": [{"id": t, "label": v["label"]} for t, v in case["dialog"][person]["topics"].items()]}
    if path == "/api/ask":
        question = str(body.get("question", ""))[:300]
        topic, say, new = g.ask(person, question)
        return {"say": say, "new": new_notes(new), "understood": not topic.startswith(UNKNOWN), "llm_error": "!" in topic}
    if path == "/api/ask_topic":
        say, new = g.ask_topic(person, body.get("topic"))
        return {"say": say, "new": new_notes(new), "understood": True, "llm_error": False}
    if path == "/api/present":
        say, new = g.present(person, body.get("clue"))
        return {"say": say, "new": new_notes(new)}
    if path == "/api/accuse":
        won, right, proof = g.accuse(body.get("culprit"), body.get("weapon"), body.get("motive"))
        enough = all(proof.get(k, 0) >= 2 for k in ("culprit", "weapon", "motive"))
        out = {"won": won, "enough_proof": enough, "proof": proof}
        if won:
            out["story"] = case["solution"]["story"]
        return out
    return {"error": "unknown path"}


TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, data, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        name = self.path.split("?")[0].lstrip("/") or "index.html"
        full = os.path.normpath(os.path.join(ROOT, "web", name))
        if not full.startswith(os.path.join(ROOT, "web")) or not os.path.isfile(full):
            return self._send(404, b"not found", "text/plain")
        self._send(200, open(full, "rb").read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n) or b"{}")
            with LOCK:
                out = handle(self.path, body)
            self._send(200, json.dumps(out, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        except Exception as exc:
            self._send(500, json.dumps({"error": str(exc)}).encode(), "application/json")


def main():
    start(CONFIG["case"])
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", CONFIG["port"]), Handler)
    except OSError:
        sys.exit("Port %d is already used by another program. Start with another one:  DETECTIVE_PORT=8778 ./run.sh" % CONFIG["port"])
    print("Detective game: http://127.0.0.1:%d" % CONFIG["port"])
    print("Language model: %s" % (("%s at %s" % (CONFIG["llm_model"], CONFIG["llm_url"])) if STATE["llm"]
                                  else "not reachable -> topic buttons instead of free questions"))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
