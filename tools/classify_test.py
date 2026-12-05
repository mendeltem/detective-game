#!/usr/bin/env python3
"""Measure how well a classifier maps free questions to topics.

Usage:
  python3 classify_test.py case.json questions.json
  python3 classify_test.py case.json questions.json --llm BASE_URL MODEL [--key-file FILE]

questions.json: [{"person": "...", "text": "...", "topic": "<topic id or unknown>"}]
The questions must be worded differently from the examples in the case file.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mystery_engine import KeywordClassifier, LLMClassifier, UNKNOWN  # noqa: E402


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    case = json.load(open(a[0], encoding="utf-8"))
    tests = json.load(open(a[1], encoding="utf-8"))
    if "--llm" in a:
        i = a.index("--llm")
        key = open(os.path.expanduser(a[a.index("--key-file") + 1])).read().strip() if "--key-file" in a else ""
        clf = LLMClassifier(a[i + 1], a[i + 2], key)
    else:
        clf = KeywordClassifier()
    ok, wrong_topic, missed, false_hit, t0 = 0, [], [], [], time.time()
    for t in tests:
        got = clf.classify(case, t["person"], t["text"])
        if got == t["topic"]:
            ok += 1
        elif t["topic"] == UNKNOWN:
            false_hit.append((t, got))
        elif got.startswith(UNKNOWN):
            missed.append((t, got))
        else:
            wrong_topic.append((t, got))
    n = len(tests)
    print("classifier: %s   %d of %d right (%.0f %%)   %.1f s per question" % (clf.name, ok, n, 100.0 * ok / n, (time.time() - t0) / n))
    print("  wrong topic (the figure answers something else, worst kind): %d" % len(wrong_topic))
    print("  not understood (the figure gives a fallback line): %d" % len(missed))
    print("  off-topic question answered anyway: %d" % len(false_hit))
    for label, lst in (("wrong", wrong_topic), ("missed", missed), ("false hit", false_hit)):
        for t, got in lst:
            print("  %-9s %-8s want %-12s got %-12s %s" % (label, t["person"], t["topic"], got, t["text"]))


if __name__ == "__main__":
    main()
