"""The desk: a small page on this machine where a person builds, picks, checks, runs and downloads.

It answers only on 127.0.0.1, opens with the shared password, and keeps that password in memory while it is open,
because every result file is locked with it.
"""

import datetime as dt
import hmac
import json
import mimetypes
import secrets
import tempfile
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from blockwork_scnd import execute, sheet, world
from blockwork_scnd.contract import ContractError
from blockwork_scnd.model import GOALS
from blockwork_scnd.workspace import SLUG, Workspace, frame_folder

LARGEST_SHEET = 20 * 1024 * 1024
LARGEST_REQUEST = 64 * 1024
TRIES, WAIT = 5, 60  # after five wrong passwords, a minute's wait
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
RULES = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "Cross-Origin-Resource-Policy": "same-origin",
}


class Refused(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class Desk:
    """Everything the page can ask for. The web part below only carries messages."""

    def __init__(self, space: Workspace):
        self.space, self.guard = space, threading.RLock()
        self.sessions: set = set()
        self.password: str | None = None
        self.wrong, self.blocked_until = 0, 0.0
        self.task: dict | None = None
        self.stop = threading.Event()

    # --- Password ----------------------------------------------------------------------------------------------------

    def set_password(self, password: str) -> str:
        if self.space.gate.is_set:
            raise Refused(409, "A password is set already.")
        self.space.gate.set(password)
        return self.sign_in(password)

    def sign_in(self, password: str) -> str:
        with self.guard:
            left = self.blocked_until - time.time()
            if left > 0:
                raise Refused(429, f"Too many wrong passwords. Wait {int(left) + 1} seconds.")
            if not self.space.gate.opens(password):
                self.wrong += 1
                if self.wrong % TRIES == 0:
                    self.blocked_until = time.time() + WAIT * (self.wrong // TRIES)
                raise Refused(403, "That password does not open the desk.")
            self.wrong, self.password = 0, password
            token = secrets.token_urlsafe(32)
            self.sessions.add(token)
            return token

    def known(self, token: str) -> bool:
        return any(hmac.compare_digest(token, held) for held in list(self.sessions))

    # --- Work that takes a while --------------------------------------------------------------------------------------

    def begin(self, case: str, kind: str, work) -> None:
        with self.guard:
            if self.task and self.task["running"]:
                raise Refused(409, "The desk is busy with another job. Wait for it, or stop it first.")
            self.stop.clear()
            task = self.task = {"case": case, "kind": kind, "running": True, "done": 0, "total": 0, "seconds_left": None, "error": None, "began": time.time()}

        def body():
            try:
                work(task)
            except ContractError as error:
                task["error"] = str(error)
            except Exception:  # the page shows a plain line, the terminal shows the rest
                traceback.print_exc()
                task["error"] = "Something broke while working. The terminal window shows the details; paste them to Claude Code."
            finally:
                task["running"] = False

        threading.Thread(target=body, daemon=True).start()

    def build(self, case_id: str) -> None:
        self.space.case(case_id)

        def work(task):
            Workspace(self.space.root).build_engines(case_id, 20, lambda done, total: task.update(done=done, total=total))

        self.begin(case_id, "engines", work)

    def simulate(self, case_id: str, run: Path) -> None:
        password = self.password

        def work(task):
            task["run"] = run.name
            done = execute.run(run, execute.workers_here(), lambda p: task.update(p), self.stop.is_set)
            if done:
                task["kind"] = "pack"
                Workspace(self.space.root).finish(case_id, run, password)

        self.begin(case_id, "run", work)

    # --- What the page shows -----------------------------------------------------------------------------------------

    def state(self) -> dict:
        cases = []
        for row in self.space.cases():
            runs = self.runs(row["id"])
            stage = "Result ready" if any(r["ready"] for r in runs) else "Run started" if runs else "Engine picked" if self.space.picked(row["id"]) else \
                "Engines built" if self.space.engines(row["id"]) else "Brief ready"
            cases.append(row | {"stage": stage})
        waiting = [p.stem for f in self.space.library().folders for p in sorted((f / "cases").glob("*.json")) if p.stem not in {c["id"] for c in cases}]
        library = self.space.library()
        return {"cases": cases, "samples": waiting, "functions": len(library.cards), "libraries": library.names, "task": self.task}

    def runs(self, case_id: str) -> list[dict]:
        out = []
        for path in sorted((self.space.folder(case_id) / "runs").glob("ENG-*/job.json"), reverse=True):
            folder, plan = path.parent, json.loads(path.read_text())["plan"]
            tasks = {t[0]: t[2] for t in execute.tasks_of(plan)}
            done = sum(tasks.get(int(p.stem), 0) for p in (folder / "blocks").glob("*.npz"))
            packs = list(folder.glob("*.scnd.zip"))
            when = dt.datetime.strptime(folder.name.split("-", 2)[2], "%Y%m%d-%H%M%S")
            out.append({"id": folder.name, "engine": folder.name[:12], "when": when.strftime("%d %b %Y, %H:%M"), "scenarios": plan["scenarios"], "done": done,
                        "ready": bool(packs), "bytes": packs[0].stat().st_size if packs else None})
        return out

    def case(self, case_id: str) -> dict:
        case, picked = self.space.case(case_id), self.space.picked(case_id)
        held = {name: self.space._load(case_id, f"engines/{picked}/{name}.json") if picked else None for name in ("first", "checked", "plan")}
        customers = [n for n in case["nodes"] if n["kind"] == "customer"]
        plan = held["plan"]
        if plan:
            plan = {k: plan[k] for k in ("mode", "scenarios", "networks", "tests", "calculations", "functions", "seconds", "minutes", "workers", "everything")} | {
                "tested": [plan["labels"][n] for n in plan["factors"]], "held": [plan["labels"][n] for n in plan["held"]]}
        return {
            "id": case_id, "title": case["title"], "sample": bool(case.get("sample")), "goal": GOALS[case["goal"]], "promise": case.get("promise"), "budget": case.get("budget"),
            "counts": case["counts"], "customers": len(customers), "sources": len(case["nodes"]) - len(customers), "hubs": len(case["hubs"]), "must_keep": case.get("must_keep", []),
            "rules": case.get("rules", []), "engines": self.space.engines(case_id), "picked": picked, "sheet": bool(held["first"]),
            "checked": held["checked"] and {"summary": held["checked"]["summary"], "notes": held["checked"]["notes"], "learned": held["checked"]["learned"]},
            "plan": plan, "runs": self.runs(case_id), "task": self.task if self.task and self.task["case"] == case_id else None,
            "busy": bool(self.task and self.task["running"]),
        }

    def world(self) -> dict:
        store = self.space.world()
        return {"size": store.size(), "credit": world.PORTWATCH_CREDIT,
                "events": [{k: e.get(k) for k in ("id", "name", "story", "likelihood", "effects", "source", "grade")} | {"use": e.get("use", "Use")} for e in store.events()]}

    # --- What the page can do ----------------------------------------------------------------------------------------

    def act(self, parts: list, body: dict) -> dict:
        space = self.space
        match parts:
            case ["samples"]:
                return {"added": space.add_sample()}
            case ["world", "portwatch"]:
                try:
                    found = world.fetch_portwatch()
                except OSError:
                    raise Refused(502, "PortWatch did not answer. Check the internet connection and try again.") from None
                have = {e["id"] for e in space.world().events()}
                new = [e for e in found if e["id"] not in have]
                for event in new:
                    space.world().add_event(event, "feed")
                return {"read": len(found), "new": len(new)}
            case ["world", "use"]:
                event = next((e for e in space.world().events() if e["id"] == body.get("id")), None)
                if event is None or body.get("use") not in ("Use", "Ignore"):
                    raise Refused(400, "That disruption is not in the World Model.")
                space.world().add_event(event | {"use": body["use"]})
                return {}
            case ["case", case_id, "engines"]:
                self.build(case_id)
            case ["case", case_id, "pick"]:
                space.pick(case_id, str(body.get("engine", "")))
                space.make_sheet(case_id, body["engine"])
            case ["case", case_id, "plan"]:
                minutes = body.get("minutes", 50)
                if not isinstance(minutes, (int, float)) or not 0.05 <= minutes <= 24 * 60:
                    raise Refused(400, "Give the time in minutes, up to a day.")
                space.plan(case_id, self.engine(case_id), minutes)
            case ["case", case_id, "start"]:
                if self.task and self.task["running"]:
                    raise Refused(409, "The desk is busy with another job. Wait for it, or stop it first.")
                self.simulate(case_id, space.start(case_id, self.engine(case_id)))
            case ["case", case_id, "continue"]:
                self.simulate(case_id, self.run_folder(case_id, str(body.get("run", ""))))
            case ["case", _, "stop"]:
                self.stop.set()
            case _:
                raise Refused(404, "There is nothing here.")
        return {}

    def engine(self, case_id: str) -> str:
        engine = self.space.picked(case_id)
        if not engine:
            raise Refused(409, "Pick an engine first.")
        return engine

    def run_folder(self, case_id: str, run: str) -> Path:
        folder = self.space.folder(case_id) / "runs" / run
        if run not in {r["id"] for r in self.runs(case_id)}:
            raise Refused(404, "That run is not here.")
        return folder

    def take_sheet(self, case_id: str, raw: bytes) -> dict:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sheet.xlsx"
            path.write_bytes(raw)
            done = self.space.read_sheet(case_id, self.engine(case_id), path)
        return {"summary": done["summary"], "notes": done["notes"], "learned": done["learned"]}


def handler(desk: Desk, port: int):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "scnd", ""

        def log_message(self, *_):
            pass

        def reply(self, status: int, body: bytes, kind: str, extra: dict | None = None) -> None:
            self.send_response(status)
            for name, value in (RULES | {"Content-Type": kind, "Content-Length": str(len(body))} | (extra or {})).items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def answer(self, body, status: int = 200, extra: dict | None = None) -> None:
            self.reply(status, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8", extra)

        def token(self) -> str:
            held = SimpleCookie(self.headers.get("Cookie", "")).get("scnd")
            return held.value if held else ""

        def cookie(self, token: str) -> dict:
            return {"Set-Cookie": f"scnd={token}; Path=/; HttpOnly; SameSite=Strict" + ("" if token else "; Max-Age=0")}

        def guarded(self, work) -> None:
            try:
                if self.headers.get("Host", "") not in hosts:  # a page elsewhere may not point its own name here
                    raise Refused(403, "This desk answers only on this machine.")
                work()
            except Refused as error:
                self.answer({"error": str(error)}, error.status)
            except ContractError as error:
                self.answer({"error": str(error)}, 400)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                traceback.print_exc()
                self.answer({"error": "Something broke. The terminal window shows the details; paste them to Claude Code."}, 500)

        def signed(self) -> None:
            if not desk.known(self.token()):
                raise Refused(401, "Sign in first.")

        def do_GET(self) -> None:
            self.guarded(self.get)

        def do_POST(self) -> None:
            self.guarded(self.post)

        def get(self) -> None:
            path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            if not path.startswith("/api/"):
                return self.file(path)
            parts = path[5:].split("/")
            if parts == ["door"]:
                return self.answer({"set": desk.space.gate.is_set, "open": desk.known(self.token())})
            self.signed()
            with desk.guard:
                match parts:
                    case ["state"]:
                        return self.answer(desk.state())
                    case ["world"]:
                        return self.answer(desk.world())
                    case ["case", case_id]:
                        return self.answer(desk.case(case_id))
                    case ["case", case_id, "sheet"]:
                        engine = desk.engine(case_id)
                        path = desk.space.engine_folder(case_id, engine) / f"numbers-{case_id}.xlsx"
                        if not path.exists():
                            desk.space.make_sheet(case_id, engine)
                        return self.reply(200, path.read_bytes(), XLSX, {"Content-Disposition": f'attachment; filename="{path.name}"'})
                    case ["case", case_id, "result", run]:
                        path = next(desk.run_folder(case_id, run).glob("*.scnd.zip"), None)
                        if path is None:
                            raise Refused(404, "That run has no result file yet.")
                        return self.reply(200, path.read_bytes(), "application/zip", {"Content-Disposition": f'attachment; filename="{path.name}"'})
            raise Refused(404, "There is nothing here.")

        def post(self) -> None:
            path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
            origin = self.headers.get("Origin")
            if self.headers.get("X-SCND") != "1" or (origin and urllib.parse.urlsplit(origin).netloc not in hosts):
                raise Refused(403, "This request came from another page.")
            parts = path.removeprefix("/api/").split("/")
            upload = len(parts) == 3 and parts[0] == "case" and parts[2] == "sheet"
            size = int(self.headers.get("Content-Length") or 0)
            if size > (LARGEST_SHEET if upload else LARGEST_REQUEST):
                self.close_connection = True
                raise Refused(413, "This file is too large. The sheet is a small Excel file.")
            raw = self.rfile.read(size)
            if upload:
                self.signed()
                with desk.guard:
                    return self.answer(desk.take_sheet(parts[1], raw))
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise Refused(400, "This request is not understood.")
            if parts in (["password"], ["signin"]):
                password = str(body.get("password", ""))
                token = desk.set_password(password) if parts == ["password"] else desk.sign_in(password)
                return self.answer({}, extra=self.cookie(token))
            self.signed()
            if parts == ["signout"]:
                desk.sessions.discard(self.token())
                return self.answer({}, extra=self.cookie(""))
            if parts == ["world", "portwatch"]:  # waits on the network, so it takes no lock
                return self.answer(desk.act(parts, body))
            with desk.guard:
                return self.answer(desk.act(parts, body))

        def file(self, path: str) -> None:
            if path in ("/", "/viewer"):
                return self.reply(302, b"", "text/plain", {"Location": "/desk/" if path == "/" else "/viewer/"})
            area, _, rest = path.lstrip("/").partition("/")
            if area not in ("desk", "viewer"):
                raise Refused(404, "There is nothing here.")
            root = frame_folder(area).resolve()
            target = (root / (rest or "index.html")).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                raise Refused(404, "There is nothing here.")
            kind = "text/javascript" if target.suffix == ".js" else mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.reply(200, target.read_bytes(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""))

    return Handler


def serve(space: Workspace, port: int = 8427, show: bool = True, ready=None) -> None:
    space.library()  # a broken library stops here, with a plain message
    desk = Desk(space)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), handler(desk, port))
    except OSError:
        raise ContractError(f"Port {port} is taken. The desk may be open already: http://127.0.0.1:{port}/ (or start it with --port {port + 1})") from None
    server.daemon_threads = True
    address = f"http://127.0.0.1:{port}/"
    print(f"The desk is open at {address}\nKeep this window open while you work. Press Control-C to close it.")
    if show:
        webbrowser.open(address)
    if ready:
        ready(server)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        desk.stop.set()
        print("\nClosed. An unfinished run carries on from where it stopped: press Continue next time.")
    finally:
        server.server_close()


__all__ = ["SLUG", "Desk", "serve", "sheet"]
