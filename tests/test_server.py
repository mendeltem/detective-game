#!/usr/bin/env python3
"""Play every case to the end over the real HTTP interface, without a language model."""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import socket
_s = socket.socket()
_s.bind(("127.0.0.1", 0))          # ask the system for a free port, so the test never meets a running program
PORT = _s.getsockname()[1]
_s.close()


def post(path, body=None):
    req = urllib.request.Request("http://127.0.0.1:%d/api/%s" % (PORT, path), data=json.dumps(body or {}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10) as r:
        return json.load(r)


def main():
    env = dict(os.environ, DETECTIVE_PORT=str(PORT), DETECTIVE_LLM_URL="off")
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "game", "server.py")], env=env, stdout=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                cases = post("start")["cases"]
                break
            except Exception:
                time.sleep(0.1)
        else:
            sys.exit("FAIL: server did not start")
        page = urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d/" % PORT, timeout=10).read()
        assert b"game.js" in page, "page not served"
        for cid in cases:
            s = post("start", {"case": cid})
            assert "solution" not in json.dumps(s), "the start data must not carry the solution"
            assert all("clue" not in o for o in s["world"]["objects"]), "objects must not say which of them are clues"
            held, grew = {}, True
            while grew:
                n = len(held)
                for o in s["world"]["objects"]:
                    for c in post("examine", {"object": o["id"]})["new"]:
                        held[c["id"]] = c
                for p in s["people"]:
                    for t in post("topics", {"person": p["id"]})["topics"]:
                        for c in post("ask_topic", {"person": p["id"], "topic": t["id"]})["new"]:
                            held[c["id"]] = c
                    for cid2 in list(held):
                        for c in post("present", {"person": p["id"], "clue": cid2})["new"]:
                            held[c["id"]] = c
                grew = len(held) > n
            case = json.load(open(os.path.join(ROOT, "cases", cid, "case.json"), encoding="utf-8"))
            sol = case["solution"]
            wrong = next(x["person"] for x in case["suspects"] if x["person"] != sol["culprit"])
            assert not post("accuse", {"culprit": wrong, "weapon": sol["weapon"], "motive": sol["motive"]})["won"], "wrong culprit won"
            r = post("accuse", {"culprit": sol["culprit"], "weapon": sol["weapon"], "motive": sol["motive"]})
            assert r["won"], "right accusation with all clues did not win: %s" % r
            assert len(held) == len(case["clues"]), "%d of %d clues reached" % (len(held), len(case["clues"]))
            print("ok   %s: %d clues collected over HTTP, right accusation wins, wrong one does not" % (cid, len(held)))
        print("RESULT: PASS")
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()
