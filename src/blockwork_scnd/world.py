"""The Supply Chain World Model: what is known about the world outside a client's own data.

Two things live here. Facts are numbers with a source, a grade and a date; a human's correction becomes the best
fact. Disruptions are events with a likelihood and an effect at each level. Client names never enter this store.
"""

import datetime as dt
import json
import sqlite3
import time
import urllib.parse
import urllib.request
from pathlib import Path

from blockwork_scnd.contract import ContractError
from blockwork_scnd.model import EFFECTS, EVENT_LEVELS

PORTWATCH = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services/portwatch_disruptions_database/FeatureServer/0/query"
PORTWATCH_CREDIT = "Source: International Monetary Fund, PortWatch, https://portwatch.imf.org"
ORIGINS = {"human": 0, "feed": 1, "seed": 2, "market": 3}  # a market rate is a second opinion: it sits beside an estimate until a person settles the two


def check_event(event: dict) -> dict:
    """A disruption the engine can read: likelihoods that add to 1, and effects it knows."""
    where = event.get("id", "a disruption")
    for key in ("id", "name", "story", "likelihood", "effects", "source", "grade"):
        if key not in event:
            raise ContractError(f"{where}: {key!r} is missing")
    chances = event["likelihood"]
    if set(chances) != set(EVENT_LEVELS) or abs(sum(chances.values()) - 1) > 1e-6 or min(chances.values()) < 0:
        raise ContractError(f"{where}: the likelihoods of off, good, mid and worst must add to 1")
    for name, values in event["effects"].items():
        if name not in EFFECTS:
            raise ContractError(f"{where}: {name!r} is no known effect; use {', '.join(EFFECTS)}")
        if len(values) != 3 or min(values) < 0:
            raise ContractError(f"{where}: {name} needs three numbers from 0, for good, mid and worst")
    if event.get("setting", "test") not in ("test", *EVENT_LEVELS):
        raise ContractError(f"{where}: the setting must be test, off, good, mid or worst")
    return event


class World:
    def __init__(self, path: Path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=20, check_same_thread=False)
        self.db.executescript("""
            create table if not exists facts (
              id integer primary key, variable text not null, item text not null, low real not null, expected real not null,
              high real not null, unit text not null, source text not null, grade text not null, origin text not null, seen_on text not null);
            create index if not exists facts_by_name on facts (variable, item);
            create table if not exists events (id text primary key, body text not null, origin text not null, seen_on text not null);
        """)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def add_fact(self, variable: str, item: str, band, unit: str, source: str, grade: str, origin: str, seen_on: str | None = None) -> None:
        low, expected, high = (float(x) for x in band)
        if not low <= expected <= high:
            raise ContractError(f"{variable} for {item}: low, expected and high must rise in that order")
        if grade not in "ABCD" or not source.strip():
            raise ContractError(f"{variable} for {item}: every fact needs a source and a grade from A to D")
        if origin not in ORIGINS:
            raise ContractError(f"{variable} for {item}: origin must be human, feed, seed or market")
        with self.db:
            self.db.execute("insert into facts (variable,item,low,expected,high,unit,source,grade,origin,seen_on) values (?,?,?,?,?,?,?,?,?,?)",
                            (variable, item, low, expected, high, unit, source, grade, origin, seen_on or dt.date.today().isoformat()))

    def fact(self, variable: str, item: str) -> dict | None:
        """The best fact: a human's before a feed's before a seed's, then the newest. Market rates are asked for by name."""
        return self._best(variable, item, "origin<>'market'")

    def market(self, variable: str, item: str) -> dict | None:
        """The newest market rate for a number."""
        return self._best(variable, item, "origin='market'")

    def _best(self, variable: str, item: str, which: str) -> dict | None:
        rows = self.db.execute(f"select low,expected,high,unit,source,grade,origin,seen_on,id from facts where variable=? and item=? and {which}", (variable, item)).fetchall()
        if not rows:
            return None
        best = min(rows, key=lambda r: (ORIGINS[r[6]], [-ord(c) for c in r[7]], -r[8]))
        return dict(zip(("low", "expected", "high", "unit", "source", "grade", "origin", "seen_on"), best[:8], strict=True))

    def add_event(self, event: dict, origin: str = "seed") -> None:
        check_event(event)
        with self.db:
            self.db.execute("insert into events values (?,?,?,?) on conflict(id) do update set body=excluded.body, origin=excluded.origin, seen_on=excluded.seen_on",
                            (event["id"], json.dumps(event, ensure_ascii=False), origin, dt.date.today().isoformat()))

    def events(self) -> list[dict]:
        return [json.loads(body) for (body,) in self.db.execute("select body from events order by id")]

    def seed(self, folder: Path) -> None:
        """Load a library's starting facts and disruptions, once each."""
        path = Path(folder) / "events.json"
        have = {e["id"] for e in self.events()}
        if path.exists():
            for event in json.loads(path.read_text(encoding="utf-8")):
                if event["id"] not in have:
                    self.add_event(event)

    def size(self) -> dict:
        one = lambda sql: self.db.execute(sql).fetchone()[0]  # noqa: E731
        return {"facts": one("select count(*) from facts"), "human": one("select count(*) from facts where origin='human'"),
                "market": one("select count(*) from facts where origin='market'"), "events": one("select count(*) from events")}


# --- Feeds -------------------------------------------------------------------------------------------------------------


def portwatch_url() -> str:
    return f"{PORTWATCH}?{urllib.parse.urlencode({'where': '1=1', 'outFields': '*', 'returnGeometry': 'false', 'f': 'json'})}"


def read_portwatch(reply: dict, country: str = "India", most: int = 25) -> list[dict]:
    """IMF PortWatch disaster records, as disruptions with cautious grade-C effects a human should check."""
    if "features" not in reply:
        said = (reply.get("error") or {}).get("message") or "nothing useful"
        raise ContractError(f"PortWatch turned the request down. It said: {str(said)[:120].rstrip(".")}. Try again in a few minutes.")
    severity = {"RED": (3, 8, 18), "ORANGE": (2, 5, 10), "GREEN": (1, 2, 4)}
    rows = [{k.lower(): v for k, v in f.get("attributes", {}).items()} for f in reply["features"]]
    rows = [r for r in rows if country.lower() in " ".join(str(v) for v in r.values()).lower()]
    rows.sort(key=lambda r: str(r.get("fromdate") or ""), reverse=True)
    out = []
    for row in rows[:most]:
        name, number = row.get("eventname") or row.get("htmlname"), row.get("eventid")
        if not name or number is None:
            continue
        days = severity.get(str(row.get("alertlevel", "GREEN")).upper(), severity["GREEN"])
        named = [p for p in str(row.get("affectedports") or "").replace(";", ",").split(",") if p.strip()]
        ports = row.get("n_affectedports") or len(named)
        out.append(check_event({
            "id": f"portwatch-{number}", "name": str(name)[:80], "kind": "port",
            "story": f"{row.get('eventtype', 'Event')} recorded by PortWatch, {ports} ports affected. Delay days are the frame's estimate from the alert level.",
            "likelihood": {"off": 0.85, "good": 0.08, "mid": 0.05, "worst": 0.02},
            "effects": {"delay_days": list(days)}, "source": PORTWATCH_CREDIT, "grade": "C", "use": "Ignore",
        }))
    return out


def fetch_portwatch(country: str = "India", opener=None, waits: tuple = (1, 2, 4, 8)) -> list[dict]:
    """PortWatch turns good requests down now and then, with a cheerful status and an error inside. So ask again."""
    opener = opener or urllib.request.urlopen
    for wait in (*waits, None):
        with opener(portwatch_url(), timeout=30) as reply:
            body = json.loads(reply.read())
        if "features" in body or wait is None:
            return read_portwatch(body, country)
        time.sleep(wait)


def fetch_ulip(*_args, **_kwargs):
    """The socket for India's Unified Logistics Interface Platform. It opens once you hold signed access of your own."""
    raise ContractError("ULIP opens after you register at goulip.in and sign its agreement. Add the feed here once you hold access.")
