"""Game logic for a mystery case: what the player holds, what a figure answers.

The engine never invents text. It picks prepared lines from the case file.
A classifier only maps the player's free question to one topic id of that figure.
"""
import json
import re
import urllib.request

UNKNOWN = "unknown"
STOP = set("der die das den dem des ein eine einen einem einer und oder aber ist sind war waren hat haben hatte "
           "sie ihr ihnen ihre ihrem ihren ich mir mich wir uns was wie wer wem wen wo wann warum wieso "
           "mit von zu zum zur im in an am auf aus bei nach vor fuer ueber um es er als auch noch nicht "
           "denn mal bitte herr frau herrn doch etwas dass ob da so nur schon man sich "
           "the a an and or is are was were you your i me we what how who where when why with of to in on at".split())


def norm(text):
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    words = re.findall(r"[a-z0-9]+", text)
    return {w[:5] for w in words if len(w) > 2 and w not in STOP}


def met(requires, held):
    for item in requires or []:
        if isinstance(item, list):
            if not any(i in held for i in item):
                return False
        elif item not in held:
            return False
    return True


def n_req(requires):
    return len(requires or [])


class KeywordClassifier:
    """No model: word overlap with the example questions. The floor every model must beat."""
    name = "keywords"

    def __init__(self, threshold=0.3):
        self.threshold = threshold

    def classify(self, case, person, question):
        q = norm(question)
        best, best_score = UNKNOWN, 0.0
        for tid, topic in case["dialog"][person]["topics"].items():
            for ex in topic["examples"] + [topic.get("label", "")]:
                e = norm(ex)
                if not q or not e:
                    continue
                score = len(q & e) / (len(q) * len(e)) ** 0.5
                if score > best_score:
                    best, best_score = tid, score
        return best if best_score >= self.threshold else UNKNOWN


class LLMClassifier:
    """Any OpenAI-compatible server (llama.cpp server, Ollama /v1, a hub). The model returns one topic id."""

    def __init__(self, base_url, model, api_key="", timeout=60, extra=None):
        self.base_url, self.model, self.api_key, self.timeout = base_url.rstrip("/"), model, api_key, timeout
        self.extra = extra or {}          # extra request fields, e.g. to switch a model's thinking off
        self.name = "llm:" + model

    def _chat(self, system, user, max_tokens):
        body = {"model": self.model, "temperature": 0, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        body.update(self.extra)
        req = urllib.request.Request(self.base_url + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + self.api_key})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=self.timeout) as r:
            return json.load(r)["choices"][0]["message"]["content"]

    def classify(self, case, person, question):
        topics = case["dialog"][person]["topics"]
        listing = "\n".join("- %s: %s. Beispiele: %s" % (tid, t.get("label", tid), " | ".join(t["examples"])) for tid, t in topics.items())
        system = ("Du ordnest die Frage eines Detektivs genau einem Thema zu. Antworte nur mit JSON der Form "
                  "{\"topic\": \"<id>\"}. Erlaubte ids:\n%s\n- %s: die Frage passt zu keinem Thema\n"
                  "Erfinde keine neuen ids. Antworte nicht auf die Frage." % (listing, UNKNOWN))
        try:
            out = self._chat(system, "Frage: " + question, 4000)
            m = re.search(r"\{[^{}]*\}", out)
            tid = json.loads(m.group(0)).get("topic") if m else None
        except Exception as exc:                      # a broken answer must never crash the game
            return UNKNOWN + "!" + type(exc).__name__
        return tid if tid in topics else UNKNOWN

    def restyle(self, case, person, line):
        """Optional: say the prepared line in the figure's voice, adding no facts."""
        p = next(x for x in case["people"] if x["id"] == person)
        system = ("Du sprichst als %s (%s). Sprechweise: %s. Gib den folgenden Satz in dieser Stimme wieder. "
                  "Behalte jede Tatsache, jede Uhrzeit, jeden Namen und jede Zahl genau. Füge nichts hinzu, "
                  "lass nichts weg. Höchstens so lang wie das Original. Nur die wörtliche Rede."
                  % (p["name"], p["role"], p.get("voice", "neutral")))
        out = self._chat(system, line, 4000).strip().strip('"')
        # guard: a re-voiced line that is empty, much longer, or has lost a number or a name is thrown away
        keep = set(re.findall(r"\d[\d.:]*", line)) | {w for w in re.findall(r"[A-ZÄÖÜ][a-zäöüß]{3,}", line)
                                                      if any(w in x["name"] for x in case["people"])}
        if not out or len(out) > 1.4 * len(line) + 20 or any(k not in out for k in keep):
            return line
        return out


class Game:
    def __init__(self, case, classifier=None):
        self.case = case
        self.clues = {c["id"]: c for c in case["clues"]}
        self.held = []
        self.classifier = classifier or KeywordClassifier()
        self.miss = {}

    # -- helpers
    def _grant(self, ids):
        new = [i for i in ids if i not in self.held]
        self.held.extend(new)
        changed = True
        while changed:                               # deductions fall into the notebook by themselves
            changed = False
            for c in self.case["clues"]:
                srcs = c["source"] if isinstance(c["source"], list) else [c["source"]]
                if c["id"] not in self.held and any(s["kind"] == "deduction" for s in srcs) and met(c.get("requires"), self.held):
                    self.held.append(c["id"])
                    new.append(c["id"])
                    changed = True
        return new

    def objects(self):
        out = {}
        for c in self.case["clues"]:
            for s in (c["source"] if isinstance(c["source"], list) else [c["source"]]):
                if s["kind"] == "object":
                    out[s["object"]] = (s, c)
        return out

    # -- player actions; each returns (text, list of new clue ids)
    def examine(self, object_id):
        s, c = self.objects()[object_id]
        if not met(c.get("requires"), self.held):
            return c.get("before", "Nichts Auffälliges. Vielleicht fehlt Ihnen noch ein Zusammenhang."), []
        return c["text"], self._grant([c["id"]])

    def ask_topic(self, person, topic):
        d = self.case["dialog"][person]
        if topic not in d["topics"]:
            n = self.miss.get(person, 0)
            self.miss[person] = n + 1
            return d["fallback"][n % len(d["fallback"])], []
        best = None
        for line in d["topics"][topic]["lines"]:
            if met(line.get("requires"), self.held) and (best is None or n_req(line.get("requires")) >= n_req(best.get("requires"))):
                best = line
        if best is None:
            return d["fallback"][0], []
        return best["say"], self._grant(best.get("gives", []))

    def ask(self, person, question):
        topic = self.classifier.classify(self.case, person, question)
        say, new = self.ask_topic(person, topic)
        return topic, say, new

    def present(self, person, clue_id):
        d = self.case["dialog"][person]
        if clue_id not in self.held:
            return "(Diesen Hinweis haben Sie noch nicht.)", []
        r = d.get("present", {}).get(clue_id)
        if not r or not met(r.get("requires"), self.held):
            return d.get("present_default", d["fallback"][0]), []
        return r["say"], self._grant(r.get("gives", []))

    def accuse(self, culprit, weapon, motive, min_proof=2):
        """Won only when all three answers are right AND the notebook holds proof for each. No lucky guesses."""
        sol = self.case["solution"]
        right = {"culprit": culprit == sol["culprit"], "weapon": weapon == sol["weapon"], "motive": motive == sol["motive"]}
        proof = {}
        for f in self.case["facts"]:
            if f.get("must"):
                proof[f["answers"]] = len([c for c in self.held if f["id"] in self.clues[c].get("supports", [])])
        proven = all(proof.get(k, 0) >= min_proof for k in ("culprit", "weapon", "motive"))
        return all(right.values()) and proven, right, proof

    # -- a player who tries everything, through the real dialog data
    def play_everything(self):
        actions, progress = 0, True
        while progress:
            before = len(self.held)
            for oid in self.objects():
                self.examine(oid); actions += 1
            for person, d in self.case["dialog"].items():
                for tid in d["topics"]:
                    self.ask_topic(person, tid); actions += 1
                for cid in list(self.held):
                    self.present(person, cid); actions += 1
            progress = len(self.held) > before
        return actions
