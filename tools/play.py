#!/usr/bin/env python3
"""Play a case as a text game in the terminal (no map, no graphics).

Usage:
  python3 play.py case.json                         questions matched by keywords (weak, for a first look)
  python3 play.py case.json --llm BASE_URL MODEL [--key-file FILE] [--voice]

Commands:  look | x <object> | ask <person> <your question> | show <person> <clue> | notes | accuse <person> <weapon> <motive> | quit
--voice lets the model re-say each prepared line in the figure's voice (facts stay fixed).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mystery_engine import Game, LLMClassifier  # noqa: E402


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    case = json.load(open(a[0], encoding="utf-8"))
    clf = None
    if "--llm" in a:
        i = a.index("--llm")
        key = open(os.path.expanduser(a[a.index("--key-file") + 1])).read().strip() if "--key-file" in a else ""
        clf = LLMClassifier(a[i + 1], a[i + 2], key)
    g = Game(case, clf)
    names = {p["id"]: p["name"] for p in case["people"]}
    print(case["title"], "\n\n" + case["intro"], "\n")

    def show_new(new):
        for cid in new:
            print("   [Notizbuch +] %s: %s" % (cid, g.clues[cid]["text"]))

    while True:
        try:
            line = input("> ").strip()
        except EOFError:
            break
        if not line:
            continue
        cmd, _, rest = line.partition(" ")
        if cmd == "quit":
            break
        elif cmd == "look":
            for pid in case["dialog"]:
                print("  person %-9s %s" % (pid, names[pid]))
            for oid, (s, c) in g.objects().items():
                print("  object %-13s %s (%s)" % (oid, s["name"], s["place"]))
            print("  weapons:", ", ".join(o["id"] for o in case["options"]["weapons"]))
            print("  motives:", ", ".join(o["id"] for o in case["options"]["motives"]))
        elif cmd == "x" and rest in g.objects():
            text, new = g.examine(rest)
            print(text)
            show_new(new)
        elif cmd == "ask" and rest.split(" ")[0] in case["dialog"]:
            person, _, question = rest.partition(" ")
            topic, say, new = g.ask(person, question)
            if "--voice" in a and clf and not topic.startswith("unknown"):
                try:
                    say = clf.restyle(case, person, say)
                except Exception:
                    pass
            print("%s (%s): %s" % (names[person], topic, say))
            show_new(new)
        elif cmd == "show" and len(rest.split()) == 2 and rest.split()[0] in case["dialog"]:
            person, cid = rest.split()
            say, new = g.present(person, cid)
            print("%s: %s" % (names[person], say))
            show_new(new)
        elif cmd == "notes":
            for cid in g.held:
                print("  %-18s %s" % (cid, g.clues[cid]["text"]))
        elif cmd == "accuse" and len(rest.split()) == 3:
            won, right, proof = g.accuse(*rest.split())
            print("Richtig: %s. Belege im Notizbuch je Antwort: %s" % (right, proof))
            if all(right.values()) and not won:
                print("Das reicht nicht für eine Anklage: Sie brauchen je zwei Belege für Täter, Waffe und Motiv.")
            if won:
                print("\nFALL GELÖST.\n" + case["solution"]["story"])
                break
        else:
            print("?  look | x <object> | ask <person> <question> | show <person> <clue> | notes | accuse <person> <weapon> <motive> | quit")


if __name__ == "__main__":
    main()
