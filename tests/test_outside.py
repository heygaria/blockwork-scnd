"""What comes from outside: a decision model and a disruption feed. Neither may stop a study or leak a client."""

import json
import urllib.error

import pytest

from blockwork_scnd.chooser import MOST_OPTIONS, GeminiChooser, RuleChooser, chooser_for
from blockwork_scnd.contract import ContractError
from blockwork_scnd.model import facts_of
from blockwork_scnd.workspace import frame_folder
from blockwork_scnd.world import World, check_event, fetch_portwatch, read_portwatch

CASE = json.loads((frame_folder("library") / "sample" / "cases" / "kettles.json").read_text())
OPTIONS = {"A": {"does": "first", "points": []}, "B": {"does": "second", "points": [("goal == 'cheapest'", 1.0, "cost study")]}}


def model(shares, seen=None):
    def send(body):
        if seen is not None:
            seen.append(body)
        names = list(body["questions"]["pick"]["criteria"])
        return {"answers": {"pick": {"probabilities": shares(names)}}}
    return send


def test_answers_are_saved_and_replayed(tmp_path):
    seen = []
    chooser = GeminiChooser("secret-key", tmp_path, send=model(lambda names: {n: 0.8 if n == "A" else 0.2 for n in names}, seen))
    first = chooser.ask("Which?", OPTIONS, {"goal": "cheapest"})
    assert first == chooser.ask("Which?", OPTIONS, {"goal": "cheapest"}) and len(seen) == 1
    assert first["by"] != "rules" and first["shares"]["A"] == pytest.approx(0.8)
    assert all("secret-key" not in p.read_text() for p in tmp_path.rglob("*.json"))


@pytest.mark.parametrize("trouble", [
    lambda body: (_ for _ in ()).throw(urllib.error.URLError("down")), lambda body: (_ for _ in ()).throw(TimeoutError()), lambda body: {}, lambda body: {"answers": {"pick": {"probabilities": {"A": 1}}}},
    lambda body: {"answers": {"pick": {"probabilities": {"A": 0, "B": 0}}}}, lambda body: {"answers": {"pick": {"probabilities": {"A": "lots", "B": 1}}}},
])
def test_any_trouble_falls_back_to_the_rules(tmp_path, trouble):
    told = GeminiChooser("secret-key", tmp_path, send=trouble).ask("Which?", OPTIONS, {"goal": "cheapest"})
    assert told["shares"] == RuleChooser().ask("Which?", OPTIONS, {"goal": "cheapest"})["shares"]
    assert "out of reach" in told["note"] and "secret-key" not in told["note"]
    assert not list(tmp_path.rglob("*.json")), "a bad answer is never saved"


def test_more_options_than_one_question_holds(tmp_path):
    many = {f"F{k}": {"does": f"does {k}", "points": []} for k in range(MOST_OPTIONS * 2 + 7)}
    sizes = []

    def send(body):
        names = list(body["questions"]["pick"]["criteria"])
        sizes.append(len(names))
        return {"answers": {"pick": {"probabilities": {n: 1 / len(names) for n in names}}}}

    shares = GeminiChooser("k", tmp_path, send=send).ask("Which?", many, {})["shares"]
    assert set(shares) == set(many) and sum(shares.values()) == pytest.approx(1) and max(sizes) <= MOST_OPTIONS


def test_facts_name_no_client_place_or_rate():
    case = json.loads(json.dumps(CASE)) | {"title": "Secret Client Ltd"}
    said = json.dumps(facts_of(case))
    names = [case["title"], *[n["name"] for n in case["nodes"]], *[h["belt"] for h in case["hubs"]]]
    assert not [n for n in names if n in said]


def test_no_key_means_rules(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert isinstance(chooser_for(tmp_path), RuleChooser)
    (tmp_path / ".env").write_text("OTHER=1\nGEMINI_API_KEY='abc'\n")
    assert chooser_for(tmp_path).key == "abc"


FEED = {"features": [
    {"attributes": {"eventid": 7, "eventtype": "TC", "eventname": "Cyclone Sample", "alertlevel": "RED", "country": "India", "fromdate": 1764547200000, "n_affectedports": 4}},
    {"attributes": {"eventid": 8, "eventtype": "EQ", "eventname": "Elsewhere", "alertlevel": "RED", "country": "Chile", "fromdate": 1764547200000}},
    {"attributes": {"eventid": 9, "country": "India"}},
]}


def test_port_feed_becomes_disruptions_that_wait_for_a_person():
    found = read_portwatch(FEED)
    assert [e["id"] for e in found] == ["portwatch-7"]
    assert found[0]["use"] == "Ignore" and found[0]["grade"] == "C" and "4 ports" in found[0]["story"]


def test_a_changed_feed_says_so():
    with pytest.raises(ContractError, match="It said: Cannot perform query"):
        read_portwatch({"error": {"code": 400, "message": "Cannot perform query"}})


def test_the_feed_is_asked_again_when_it_stumbles():
    answers = [{"error": {"code": 400, "message": "Cannot perform query"}}, {"error": {"code": 400}}, FEED]
    asked = []

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            asked.append(1)
            return json.dumps(answers[min(len(asked), len(answers)) - 1]).encode()

    assert len(fetch_portwatch(opener=lambda url, timeout: Reply(), waits=(0, 0, 0))) == 1 and len(asked) == 3
    asked.clear()
    answers.pop()
    with pytest.raises(ContractError, match="turned the request down"):
        fetch_portwatch(opener=lambda url, timeout: Reply(), waits=(0, 0))
    assert len(asked) == 3


def test_best_fact_wins(tmp_path):
    world = World(tmp_path / "w.sqlite")
    world.add_fact("rent", "x", (1, 2, 3), "INR", "a list", "D", "seed", "2026-01-01")
    world.add_fact("rent", "x", (4, 5, 6), "INR", "a feed", "B", "feed", "2026-01-01")
    assert world.fact("rent", "x")["expected"] == 5
    world.add_fact("rent", "x", (7, 7, 7), "INR", "Checked by a person", "A", "human", "2025-01-01")
    world.add_fact("rent", "x", (8, 9, 10), "INR", "a newer feed", "B", "feed", "2026-06-01")
    assert world.fact("rent", "x")["expected"] == 7, "a person's figure outranks a newer feed"
    for bad in ((3, 2, 1), (1, 2, 3)):
        with pytest.raises(ContractError):
            world.add_fact("rent", "x", bad, "INR", "" if bad[0] == 1 else "s", "B", "feed")


def test_disruption_must_make_sense():
    good = {"id": "e", "name": "E", "story": "s", "likelihood": {"off": 0.7, "good": 0.1, "mid": 0.1, "worst": 0.1}, "effects": {"freight": [1, 1.1, 1.2]}, "source": "s", "grade": "D"}
    assert check_event(dict(good))
    for bad in ({"likelihood": {"off": 1}}, {"effects": {"magic": [1, 1, 1]}}, {"effects": {"freight": [1, 2]}}, {"setting": "loud"}):
        with pytest.raises(ContractError):
            check_event(good | bad)
