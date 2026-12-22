"""Who scores the real choices: rules on each card, or a decision model behind a small adapter.

Both answer the same question: "for this job, how likely is each allowed function to be the right one?"
Rules decide what is allowed first, so a decision model can only pick something that already fits.
"""

import hashlib
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path

from blockwork_scnd.contract import rule_holds

ADAPTER = "decision-adapter-1"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
GEMINI_MODEL = "gemini-decision-2"
MOST_OPTIONS = 255  # the model's limit for one question


def by_rules(options, facts: dict) -> tuple[dict, dict]:
    """Points from each card's own rules, turned into shares that add to 1. Returns the shares and the reasons."""
    points, reasons = {}, {}
    for name, rows in options.items():
        hits = [(p, why) for rule, p, why in rows["points"] if rule_holds(rule, facts, name)]
        points[name] = sum(p for p, _ in hits)
        reasons[name] = [why for _, why in hits]
    top = max(points.values())
    weights = {name: math.exp(p - top) for name, p in points.items()}
    total = sum(weights.values())
    return {name: w / total for name, w in weights.items()}, reasons


class RuleChooser:
    name = "rules"

    def ask(self, question: str, options: dict, facts: dict) -> dict:
        shares, reasons = by_rules(options, facts)
        return {"by": self.name, "shares": shares, "reasons": reasons}


class GeminiChooser:
    """Gemini Decision 2, with every answer saved so the same question replays without a second call.

    The request carries the job, each option's description and the facts of the case. The facts hold no client
    name, no place name and no rate.
    """

    name = GEMINI_MODEL

    def __init__(self, key: str, memory: Path, *, send=None, timeout: float = 20.0):
        self.key, self.memory, self.timeout = key, Path(memory), timeout
        self.send = send or self._send
        self.fallback = RuleChooser()

    def _send(self, body: dict) -> dict:
        request = urllib.request.Request(
            GEMINI_URL, data=json.dumps(body).encode(), method="POST",
            headers={"x-goog-api-key": self.key, "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as reply:
            return json.loads(reply.read())

    def _one(self, question: str, criteria: dict, facts: dict) -> dict:
        body = {
            "model": GEMINI_MODEL,
            "input": "Facts of the case:\n" + "\n".join(f"- {k}: {v}" for k, v in sorted(facts.items())),
            "questions": {"pick": {"type": "choice", "instructions": question, "criteria": criteria}},
        }
        key = hashlib.sha256(json.dumps([ADAPTER, body], sort_keys=True).encode()).hexdigest()
        saved = self.memory / f"{key}.json"
        if saved.exists():
            return json.loads(saved.read_text())["shares"]
        answer = self.send(body)["answers"]["pick"]["probabilities"]
        if set(answer) != set(criteria) or not all(isinstance(p, (int, float)) and 0 <= p <= 1 for p in answer.values()):
            raise ValueError("the decision model's answer does not match the options")
        total = sum(answer.values())
        if not total > 0:
            raise ValueError("the decision model gave every option zero")
        shares = {name: p / total for name, p in answer.items()}
        self.memory.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps({"adapter": ADAPTER, "model": GEMINI_MODEL, "request": body, "shares": shares}, indent=1))
        return shares

    def ask(self, question: str, options: dict, facts: dict) -> dict:
        rules = self.fallback.ask(question, options, facts)
        try:
            criteria = {name: row["does"] for name, row in options.items()}
            if len(criteria) <= MOST_OPTIONS:
                shares = self._one(question, criteria, facts)
            else:  # too many for one question: pick the group first, then the function inside each group
                names = list(criteria)
                size = math.ceil(len(names) / math.ceil(len(names) / MOST_OPTIONS))
                groups = [names[k:k + size] for k in range(0, len(names), size)]
                about = {f"group-{k}": "; ".join(criteria[n] for n in group[:12]) for k, group in enumerate(groups)}
                outer = self._one(question + " Pick the group that holds the best function.", about, facts)
                shares = {}
                for k, group in enumerate(groups):
                    inner = self._one(question, {n: criteria[n] for n in group}, facts) if len(group) > 1 else {group[0]: 1.0}
                    shares.update({n: outer[f"group-{k}"] * p for n, p in inner.items()})
            return {"by": self.name, "shares": shares, "reasons": rules["reasons"]}
        except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError, OSError) as error:
            # HTTPError is a URLError. The message never includes the key or the request.
            note = f"the decision model was out of reach ({type(error).__name__}), so the rules on each card decided"
            return {**rules, "by": "rules", "note": note}


def chooser_for(workspace: Path) -> RuleChooser | GeminiChooser:
    """The decision model when a key sits in the workspace's .env file or the environment, else the rules."""
    key = os.environ.get("GEMINI_API_KEY", "")
    env = Path(workspace) / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GEMINI_API_KEY="):
                key = line.split("=", 1)[1].strip().strip("'\"")
    return GeminiChooser(key, Path(workspace) / "decisions") if key else RuleChooser()
