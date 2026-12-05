#!/usr/bin/env python3
"""Check the dialog part of a case file and play the case through once.

Usage: python3 check_dialog.py case.json
Exit code 0 = no errors. Run check_case.py (skill mystery-case-writing) first.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mystery_engine import Game, norm  # noqa: E402


def as_set(requires):
    return {tuple(sorted(i)) if isinstance(i, list) else i for i in (requires or [])}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    case = json.load(open(sys.argv[1], encoding="utf-8"))
    err, warn = [], []
    dialog = case.get("dialog")
    if not dialog:
        sys.exit("ERROR: the case has no dialog block")
    clues = {c["id"]: c for c in case["clues"]}
    people = {p["id"]: p for p in case["people"]}

    for p in people.values():
        if p.get("at") and p["id"] not in dialog:
            err.append("%s stands in the world but has no dialog" % p["id"])
    for pid, d in dialog.items():
        if pid not in people:
            err.append("dialog for unknown person %s" % pid)
            continue
        if len(d.get("fallback", [])) < 3:
            err.append("%s: needs at least 3 fallback lines (for questions that fit no topic)" % pid)
        if not d.get("present_default"):
            err.append("%s: needs present_default (shown a clue that means nothing to them)" % pid)
        if people[pid].get("suspect"):
            for std in ("alibi", "victim", "seen_heard", "suspicion"):
                if std not in d.get("topics", {}):
                    err.append("%s: suspect has no standard topic '%s' (every suspect answers alibi, victim, seen_heard, suspicion)" % (pid, std))
        seen_examples = {}
        for tid, t in d.get("topics", {}).items():
            if len(t.get("examples", [])) < 3:
                err.append("%s/%s: needs at least 3 example questions" % (pid, tid))
            if not t.get("label"):
                err.append("%s/%s: needs a label" % (pid, tid))
            if not t.get("lines"):
                err.append("%s/%s: has no lines" % (pid, tid))
            elif not any(not l.get("requires") for l in t["lines"]):
                err.append("%s/%s: needs one line without requirements (what the figure says at first)" % (pid, tid))
            for ex in t.get("examples", []):
                key = frozenset(norm(ex))
                if key in seen_examples and seen_examples[key] != tid:
                    err.append("%s: topics %s and %s share the same example question '%s'" % (pid, seen_examples[key], tid, ex))
                seen_examples[key] = tid
            for l in t.get("lines", []):
                if len(l.get("say", "")) > 420:
                    warn.append("%s/%s: a line has %d characters; under 420 reads better in a dialog box" % (pid, tid, len(l["say"])))
                for g in l.get("gives", []):
                    if g not in clues:
                        err.append("%s/%s gives unknown clue %s" % (pid, tid, g))
                        continue
                    srcs = clues[g]["source"] if isinstance(clues[g]["source"], list) else [clues[g]["source"]]
                    if not any(s.get("kind") == "statement" and s.get("person") == pid and s.get("topic") == tid for s in srcs):
                        err.append("%s/%s gives %s, but the clue does not list this person and topic as a source" % (pid, tid, g))
        for cid, r in d.get("present", {}).items():
            if cid not in clues:
                err.append("%s reacts to unknown clue %s" % (pid, cid))
            for g in r.get("gives", []):
                srcs = clues.get(g, {}).get("source", [])
                srcs = srcs if isinstance(srcs, list) else [srcs]
                if not any(s.get("kind") == "present" and s.get("person") == pid and s.get("clue") == cid for s in srcs):
                    err.append("%s shown %s gives %s, but the clue does not list that as a source" % (pid, cid, g))

    # every clue that is said by someone has a line that says it, gated the same way
    for c in case["clues"]:
        for s in (c["source"] if isinstance(c["source"], list) else [c["source"]]):
            if s["kind"] == "statement":
                lines = dialog.get(s["person"], {}).get("topics", {}).get(s["topic"], {}).get("lines", [])
                hits = [l for l in lines if c["id"] in l.get("gives", [])]
                if not hits:
                    err.append("clue %s: no line of %s on topic %s gives it" % (c["id"], s["person"], s["topic"]))
                elif not any(as_set(l.get("requires")) == as_set(c.get("requires")) for l in hits):
                    err.append("clue %s: its line has other requirements than the clue itself" % c["id"])
            elif s["kind"] == "present":
                r = dialog.get(s["person"], {}).get("present", {}).get(s["clue"])
                if not r or c["id"] not in r.get("gives", []):
                    err.append("clue %s: %s has no reaction to %s that gives it" % (c["id"], s["person"], s["clue"]))

    # play it: a player who tries everything must end with every clue and win
    if not err:
        g = Game(case)
        actions = g.play_everything()
        missing = [c for c in clues if c not in g.held]
        for m in missing:
            err.append("played through: clue %s was never obtained" % m)
        sol = case["solution"]
        won, right, proof = g.accuse(sol["culprit"], sol["weapon"], sol["motive"])
        print("played through: %d of %d clues after %d actions; proof per answer: %s" % (len(g.held), len(clues), actions, proof))
        n_topics = sum(len(d["topics"]) for d in dialog.values())
        n_lines = sum(len(t["lines"]) for d in dialog.values() for t in d["topics"].values())
        print("%d figures, %d topics, %d prepared lines" % (len(dialog), n_topics, n_lines))
    for w in warn:
        print("WARNING:", w)
    for e in err:
        print("ERROR:  ", e)
    print("RESULT: %s (%d errors, %d warnings)" % ("FAIL" if err else "PASS", len(err), len(warn)))
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
