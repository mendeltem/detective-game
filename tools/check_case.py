#!/usr/bin/env python3
"""Check a mystery case file: references, fairness, solvability.

Usage: python3 check_case.py case.json
Exit code 0 = no errors (warnings allowed), 1 = errors.
The fairness rules are in ../SKILL.md, the file format in ../references/case_format.md.
"""
import json
import sys

MIN_CLUES = 3        # three-clue rule: clues per fact the player must reach
MIN_AFTER_LOSS = 2   # clues that must remain when any one source is missed
MIN_CLEARED = 2      # clues that clear an innocent suspect


def minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def sources_of(clue):
    s = clue.get("source", [])
    return s if isinstance(s, list) else [s]


def source_key(src):
    kind = src.get("kind")
    if kind == "object":
        return "object:%s/%s" % (src.get("place"), src.get("object"))
    if kind in ("statement", "present"):
        return "person:%s" % src.get("person")
    return "deduction"


def requirement_met(requires, held):
    """requires: list; a string = needed, a list inside = any one of these."""
    for item in requires:
        if isinstance(item, list):
            if not any(i in held for i in item):
                return False
        elif item not in held:
            return False
    return True


def flat(requires):
    out = []
    for item in requires:
        out.extend(item if isinstance(item, list) else [item])
    return out


def reachable(clues, removed=frozenset()):
    """Clue ids a thorough player can collect. removed = set of (clue id, source index)."""
    held, rounds, changed = set(), 0, True
    while changed:
        changed = False
        new = []
        for c in clues:
            if c["id"] in held:
                continue
            alive = [i for i in range(len(sources_of(c))) if (c["id"], i) not in removed]
            if alive and requirement_met(c.get("requires", []), held):
                new.append(c["id"])
        if new:
            held.update(new)
            rounds += 1
            changed = True
    return held, rounds


def check(case):
    err, warn, info = [], [], []
    people = {p["id"]: p for p in case.get("people", [])}
    places = {p["id"]: p for p in case.get("places", [])}
    facts = {f["id"]: f for f in case.get("facts", [])}
    clues = case.get("clues", [])
    clue_ids = [c["id"] for c in clues]
    by_id = {c["id"]: c for c in clues}
    suspects = case.get("suspects", [])
    suspect_ids = [s["person"] for s in suspects]
    crime = case.get("crime", {})
    sol = case.get("solution", {})

    # ---- 1. references resolve
    for key in ("id", "title", "language", "intro", "crime", "solution", "options",
                "people", "places", "timeline", "facts", "clues", "suspects"):
        if key not in case:
            err.append("missing top-level key: %s" % key)
    if len(set(clue_ids)) != len(clue_ids):
        err.append("duplicate clue ids")
    for c in clues:
        for f in c.get("supports", []):
            if f not in facts:
                err.append("clue %s supports unknown fact %s" % (c["id"], f))
        for r in flat(c.get("requires", [])):
            if r not in by_id:
                err.append("clue %s requires unknown clue %s" % (c["id"], r))
        if c.get("type") not in ("object", "statement", "contradiction", "check"):
            err.append("clue %s: type must be object, statement, contradiction or check" % c["id"])
        if not sources_of(c):
            err.append("clue %s has no source" % c["id"])
        for s in sources_of(c):
            k = s.get("kind")
            if k == "object":
                if s.get("place") not in places:
                    err.append("clue %s: unknown place %s" % (c["id"], s.get("place")))
                elif not places[s["place"]].get("on_map", True):
                    err.append("clue %s: object lies in a place that is not on the map" % c["id"])
                if not s.get("object") or not s.get("name"):
                    err.append("clue %s: object source needs object id and name" % c["id"])
            elif k == "statement":
                if s.get("person") not in people:
                    err.append("clue %s: unknown person %s" % (c["id"], s.get("person")))
                if not s.get("topic"):
                    err.append("clue %s: statement source needs a topic" % c["id"])
            elif k == "present":
                if s.get("person") not in people:
                    err.append("clue %s: unknown person %s" % (c["id"], s.get("person")))
                if s.get("clue") not in by_id:
                    err.append("clue %s: present source names unknown clue" % c["id"])
            elif k != "deduction":
                err.append("clue %s: unknown source kind %s" % (c["id"], k))
    if err:
        return err, warn, info

    # ---- 2. solution
    if sol.get("culprit") not in suspect_ids:
        err.append("solution.culprit must be one of the suspects")
    opts = case.get("options", {})
    for field in ("weapon", "motive"):
        choices = [o["id"] for o in opts.get(field + "s", [])]
        if sol.get(field) not in choices:
            err.append("solution.%s is not among options.%ss" % (field, field))
        if len(choices) < 3:
            err.append("options.%ss needs at least 3 choices (decoys)" % field)
    answers = {f.get("answers"): f["id"] for f in facts.values()}
    for a in ("culprit", "weapon", "time", "motive"):
        if a not in answers:
            err.append("no fact with answers = %s" % a)
        elif not facts[answers[a]].get("must"):
            err.append("fact %s (answers %s) must have must = true" % (answers[a], a))

    # ---- 3. suspects
    if not 3 <= len(suspects) <= 6:
        warn.append("%d suspects; 3 to 6 work best" % len(suspects))
    for s in suspects:
        for field in ("motive", "lie", "alibi_claim"):
            if not s.get(field):
                err.append("suspect %s has no %s" % (s["person"], field))
        if s["person"] != sol.get("culprit") and ("cleared:" + s["person"]) not in answers:
            err.append("innocent suspect %s has no fact with answers = cleared:%s" % (s["person"], s["person"]))

    flagged = sorted(p["id"] for p in people.values() if p.get("suspect"))
    if flagged != sorted(suspect_ids):
        err.append("people[].suspect (%s) and the suspects list (%s) do not name the same persons"
                   % (", ".join(flagged), ", ".join(sorted(suspect_ids))))
    object_ids = {s["object"] for c in clues for s in sources_of(c) if s.get("kind") == "object"}
    for wc in case.get("world_constraints", []):
        if wc.get("type") == "on_path" and wc.get("object") not in object_ids:
            err.append("world constraint on_path: %s is not the object id of any clue" % wc.get("object"))

    # ---- 4. timeline
    tl = case.get("timeline", [])
    t_crime = minutes(crime.get("time", "00:00"))
    for e in tl:
        if e["who"] not in people:
            err.append("timeline: unknown person %s" % e["who"])
        if e["place"] not in places:
            err.append("timeline: unknown place %s" % e["place"])
        if minutes(e["to"]) <= minutes(e["from"]):
            err.append("timeline: %s %s-%s ends before it starts" % (e["who"], e["from"], e["to"]))
    for pid in people:
        mine = sorted((e for e in tl if e["who"] == pid), key=lambda e: minutes(e["from"]))
        for a, b in zip(mine, mine[1:]):
            if minutes(b["from"]) < minutes(a["to"]):
                err.append("timeline: %s is in two places at %s" % (pid, b["from"]))

    def place_at(pid, t):
        for e in tl:
            if e["who"] == pid and minutes(e["from"]) <= t < minutes(e["to"]):
                return e["place"]
        return None

    for pid in suspect_ids + [crime.get("victim")]:
        where = place_at(pid, t_crime)
        if where is None:
            err.append("timeline: no entry for %s at the crime time %s" % (pid, crime.get("time")))
        elif pid in (sol.get("culprit"), crime.get("victim")) and where != crime.get("place"):
            err.append("timeline: %s is not at the crime place at the crime time" % pid)
        elif pid in suspect_ids and pid != sol.get("culprit") and where == crime.get("place"):
            err.append("timeline: innocent %s is at the crime place at the crime time" % pid)

    # ---- 5. solvability: every clue reachable
    held, rounds = reachable(clues)
    for cid in clue_ids:
        if cid not in held:
            err.append("clue %s can never be reached (requirement loop or missing start)" % cid)
    if not any(not c.get("requires") for c in clues):
        err.append("no clue without requirements: the player has nowhere to start")

    # ---- 6. three-clue rule with real variety
    def support(fid, have):
        return [c for c in clues if fid in c.get("supports", []) and c["id"] in have]

    for f in facts.values():
        sup = support(f["id"], held)
        need = MIN_CLUES if f.get("must") else MIN_CLEARED
        if len(sup) < need:
            err.append("fact %s has %d reachable clue(s), needs %d" % (f["id"], len(sup), need))
        if f.get("must"):
            types = {c["type"] for c in sup}
            keys = {source_key(s) for c in sup for s in sources_of(c)}
            if len(types) < 2:
                err.append("fact %s: all clues are of one type (%s); mix object, statement, contradiction, check"
                           % (f["id"], ", ".join(types)))
            if len(keys) < 3:
                err.append("fact %s: clues come from only %d source(s); needs 3 different" % (f["id"], len(keys)))

    # ---- 7. bottlenecks: miss any one source, the case must stay solvable
    for c in clues:
        for i in range(len(sources_of(c))):
            have, _ = reachable(clues, frozenset({(c["id"], i)}))
            for f in facts.values():
                if f.get("must") and len(support(f["id"], have)) < MIN_AFTER_LOSS:
                    err.append("bottleneck: if the player misses %s (source %d), fact %s keeps only %d clue(s)"
                               % (c["id"], i + 1, f["id"], len(support(f["id"], have))))

    # ---- 8. no smoking gun, culprit gives himself away
    must_ids = [f["id"] for f in facts.values() if f.get("must")]
    for c in clues:
        if not c.get("requires") and len([f for f in c.get("supports", []) if f in must_ids]) >= 3:
            err.append("smoking gun: clue %s is free to find and supports 3 or more solution facts" % c["id"])
    if "culprit" in answers:
        if not any(c["type"] == "contradiction" for c in support(answers["culprit"], held)):
            err.append("no contradiction clue against the culprit: only the culprit's story should contradict itself")

    # ---- 8b. this is a game of questions: things alone must not prove who did it
    silent = [c for c in clues if all(s.get("kind") in ("object", "deduction") for s in sources_of(c))]
    have, _ = reachable(silent)
    if "culprit" in answers and len([c for c in silent if c["id"] in have and answers["culprit"] in c.get("supports", [])]) >= MIN_AFTER_LOSS:
        err.append("the culprit can be proven by examining things alone, without asking anybody a question")

    # ---- 9. world constraints name known places
    for wc in case.get("world_constraints", []):
        for key in ("from", "to", "a", "b", "room", "near", "far"):
            if key in wc and wc[key] not in places:
                err.append("world constraint %s: unknown place %s" % (wc.get("type"), wc[key]))
        for a in wc.get("avoid", []):
            if a not in places:
                err.append("world constraint %s: unknown place %s" % (wc.get("type"), a))
    if not case.get("world_constraints"):
        warn.append("no world_constraints: statements about seeing or hearing need them")
    for p in people.values():
        if p.get("at") and p["at"] not in places:
            err.append("person %s stands at unknown place %s" % (p["id"], p["at"]))

    info.append("%d clues, %d facts, %d suspects; a thorough player needs %d rounds of unlocking"
                % (len(clues), len(facts), len(suspects), rounds))
    for f in facts.values():
        sup = support(f["id"], held)
        info.append("  %-22s %d clues (%s)" % (f["id"], len(sup), ", ".join(sorted({c["type"] for c in sup}))))
    return err, warn, info


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as fh:
        case = json.load(fh)
    err, warn, info = check(case)
    for line in info:
        print(line)
    for w in warn:
        print("WARNING:", w)
    for e in err:
        print("ERROR:  ", e)
    print("RESULT: %s (%d errors, %d warnings)" % ("FAIL" if err else "PASS", len(err), len(warn)))
    sys.exit(1 if err else 0)


if __name__ == "__main__":
    main()
