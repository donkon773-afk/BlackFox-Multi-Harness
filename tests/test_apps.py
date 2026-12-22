import base64
import contextlib
import hashlib
import http.client
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hub"))

import apps  # noqa: E402
import harness_hub  # noqa: E402
from mcp_server import TOOLS, McpServer  # noqa: E402
from router import RouterManager  # noqa: E402
from store import Store  # noqa: E402
from test_router import Fake  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "app-v1.json"
# Та же строка — в crates/bf-apps/tests/contract.rs: меняя пример, замените его в обоих местах.
FIXTURE_SHA = "6c03321efac3998c2ca77e74d17406f7070ce4ace2595c4f35646ede23f3e766"
FX = json.loads(FIXTURE.read_text("utf-8"))


def manifest(case: dict) -> str:
    m = {k: v for k, v in FX["base"].items() if k not in case.get("remove", [])}
    return json.dumps(m | case.get("set", {}), ensure_ascii=False)


class Bus:
    def __init__(self):
        self.sent = []

    def publish(self, scope, payload):
        self.sent.append((scope, payload["type"]))


class ContractTests(unittest.TestCase):
    """Примеры, общие с крейтом bf-apps."""

    def test_fixture_is_the_shared_one(self):
        self.assertEqual(hashlib.sha256(FIXTURE.read_bytes().replace(b"\r", b"")).hexdigest(), FIXTURE_SHA)

    def test_manifests(self):
        for case in FX["manifests"]:
            with self.subTest(case["name"]):
                try:
                    apps.parse(manifest(case))
                    got = None
                except apps.BadManifest as e:
                    got = e.code
                self.assertEqual(got, case["error"])

    def test_states(self):
        for case in FX["states"]:
            with self.subTest(case["name"]):
                m = apps.parse(manifest(case))
                st = apps.classify(m, case["observed"], case["observed"]["exe_exists"])
                self.assertEqual(st, case["expect"])
                self.assertEqual(apps.refusal(m, st), case["refusal"])

    def test_private_environment(self):
        for keep, items in ((True, FX["env"]["keep"]), (False, FX["env"]["drop"])):
            for name, value in items:
                self.assertEqual(apps.is_private_env(name, value), not keep, name)

    def test_not_json_is_refused(self):
        for text in ("{", "[]", '{"schema": NaN}', '{"schema":"blackfox.app.v1","title":"\\ud800"}', "[" * 100000):
            with self.assertRaises(apps.BadManifest) as e:
                apps.parse(text)
            self.assertEqual(e.exception.code, "format", text[:20])

    def test_one_broken_file_does_not_hide_the_others(self):
        with tempfile.TemporaryDirectory() as d:
            good = manifest({})
            Path(d, "demo.json").write_text("\ufeff" + good, "utf-8")
            Path(d, "copy.json").write_text(good, "utf-8")
            Path(d, "broken.json").write_text("{", "utf-8")
            Path(d, "ansi.json").write_bytes("ключ".encode("cp1251"))
            found, bad = apps.load_dir(Path(d))
            self.assertEqual([m["id"] for m in found], ["demo"])
            self.assertEqual([(b["file"], b["code"]) for b in bad],
                             [("ansi.json", "read"), ("broken.json", "format"), ("copy.json", "name")])
            self.assertEqual(apps.load_dir(Path(d, "нет такой")), ([], []))


@unittest.skipUnless(os.name == "nt", "процессы и порты — через WinAPI")
class Sample(unittest.TestCase):
    """Настоящий запуск безобидной программы: ping.exe под своим именем, который ждёт полминуты."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.exe = self.tmp / "program" / f"bfh-sample-{os.getpid()}.exe"
        self.exe.parent.mkdir()
        shutil.copy(Path(os.environ["SystemRoot"], "System32", "PING.EXE"), self.exe)
        self.folder = self.tmp / "apps"
        self.folder.mkdir()
        self.bus = Bus()
        self.mgr = apps.AppManager(self.tmp, self.bus, self.folder)
        self.addCleanup(self.stop)

    def stop(self):
        for p in self.mgr.children.values():
            p.kill()
            p.wait()

    def add(self, app_id: str, **over):
        m = {"schema": apps.SCHEMA, "id": app_id, "title": app_id.title(), "exe": str(self.exe),
             "args": ["-n", "30", "127.0.0.1"], "launch": {"policy": "user"}} | over
        (self.folder / f"{app_id}.json").write_text(json.dumps(m), "utf-8")

    def state(self, app_id: str) -> dict:
        return next(a for a in self.mgr.list() if a["id"] == app_id)


class ManagerTests(Sample):
    def test_owner_opens_once_and_only_by_id(self):
        self.add("sample")
        self.assertEqual(self.state("sample")["state"], "stopped")
        pid = self.mgr.launch("sample", owner=True)["pid"]
        now = self.state("sample")
        self.assertEqual((now["state"], now["pid"], now["can_launch"]), ("running", pid, False))
        self.assertNotIn(str(self.tmp), json.dumps(self.mgr.list(), ensure_ascii=False))  # пути наружу не уходят
        with self.assertRaisesRegex(RuntimeError, "уже запущена"):
            self.mgr.launch("sample", owner=True)
        with self.assertRaises(KeyError):
            self.mgr.launch("../sample", owner=True)
        self.assertIn(("apps", "app_started"), self.bus.sent)

    def test_heavy_program_needs_an_answer_and_services_stay_untouched(self):
        self.add("heavy", launch={"policy": "confirm"})
        self.add("service", protected=True)
        self.add("closed", launch={"policy": "never"})
        self.add("gone", exe=str(self.tmp / "gone.exe"))
        with self.assertRaisesRegex(ValueError, "нужно подтверждение"):
            self.mgr.launch("heavy", owner=True)
        for app_id in ("service", "closed", "gone"):
            with self.assertRaises(RuntimeError):
                self.mgr.launch(app_id, confirmed=True, owner=True)
        self.assertEqual(self.mgr.children, {})
        self.mgr.launch("heavy", confirmed=True, owner=True)
        self.assertEqual(self.state("heavy")["state"], "running")

    def test_agent_only_asks_until_the_owner_decides(self):
        self.add("sample")
        mcp = McpServer(None, None, None)
        mcp.apps = self.mgr

        def call(name, **args):
            r = mcp.handle({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}, "codex")
            return r["result"]["isError"], r["result"]["content"][0]["text"]

        err, text = call("app_launch", id="sample", reason="проверить")
        ask = json.loads(text)
        self.assertEqual((err, ask["status"], self.mgr.children), (False, "pending", {}))
        # повтор не плодит просьбы
        self.assertEqual(json.loads(call("app_launch", id="sample", reason="ещё")[1])["id"], ask["id"])
        self.assertEqual(len(self.mgr.inbox()["pending"]), 1)
        # просьба переживает перезапуск хаба
        self.mgr = mcp.apps = apps.AppManager(self.tmp, self.bus, self.folder)
        self.assertEqual(self.mgr.decide(ask["id"], False, owner=False)["status"], "rejected")
        self.assertEqual(self.mgr.children, {})
        with self.assertRaises(ValueError):
            self.mgr.decide(ask["id"], True, owner=True)

        ask = json.loads(call("app_launch", id="sample", reason="проверить")[1])
        self.assertEqual(self.mgr.decide(ask["id"], True, owner=True)["status"], "done")
        listed = json.loads(call("app_list")[1])
        self.assertEqual(listed["apps"][0]["state"], "running")
        self.assertEqual([r["status"] for r in listed["requests"]], ["done", "rejected"])
        self.assertEqual(call("app_launch", id="sample", reason="ещё раз"), (True, "Sample: уже запущена"))
        self.assertTrue(call("app_launch", id="C:/Windows/notepad.exe", reason="x")[0])

    def test_agent_starts_itself_only_where_the_manifest_allows(self):
        self.add("free", launch={"policy": "user", "agent": True})
        self.add("service", launch={"policy": "user", "agent": True}, protected=True)
        self.assertEqual(self.mgr.submit("free", "codex")["status"], "started")
        with self.assertRaises(RuntimeError):
            self.mgr.submit("service", "codex")

    def test_cloud_clients_do_not_see_programs(self):
        mcp = McpServer(None, None, None)
        mcp.apps = self.mgr
        names = {t["name"] for t in mcp.handle({"id": 1, "method": "tools/list"}, "cloud:x", True)["result"]["tools"]}
        self.assertFalse({"app_list", "app_launch"} & names)
        r = mcp.handle({"id": 2, "method": "tools/call", "params": {"name": "app_launch", "arguments": {"id": "x"}}},
                       "cloud:x", True)
        self.assertTrue(r["result"]["isError"])

    def test_child_gets_no_keys_and_no_hub_folder(self):
        # cmd печатает своё окружение и рабочую папку в файл рядом с собой
        shell = self.tmp / f"bfh-shell-{os.getpid()}.exe"
        shutil.copy(Path(os.environ["SystemRoot"], "System32", "cmd.exe"), shell)
        self.add("shell", exe=str(shell), args=["/c", "set > env.txt & cd > dir.txt"])
        os.environ["DEMO_API_KEY"] = "x"
        self.addCleanup(os.environ.pop, "DEMO_API_KEY", None)
        self.mgr.launch("shell", owner=True)
        self.assertEqual(self.mgr.children["shell"].wait(20), 0)
        env = {line.split("=")[0].upper() for line in (self.tmp / "env.txt").read_text("oem").splitlines()}
        # без assertIn: сообщение об ошибке напечатало бы всё окружение
        self.assertFalse("DEMO_API_KEY" in env)
        self.assertTrue("SYSTEMROOT" in env)
        self.assertEqual(Path((self.tmp / "dir.txt").read_text("oem").strip()).resolve(), self.tmp.resolve())


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class HubServer(Sample):
    """Настоящий сервер хаба на свободном порту; его папка и папка программ — временные."""

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "harness"
        (self.root / "hub").mkdir(parents=True)
        for name, value in (("DATA", self.tmp), ("HUB_DIR", self.root / "hub")):
            patch = mock.patch.object(harness_hub, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        mcp = McpServer(None, None, None)
        mcp.apps = self.mgr
        cfg = harness_hub.load_config(None)
        self.token, self.key = cfg["token"], harness_hub.ensure_owner_key(cfg)
        self.fake = Fake()
        self.router = RouterManager(self.tmp)
        self.router.client = self.fake
        app = SimpleNamespace(cfg=cfg, owner_key=self.key, apps=self.mgr, mcp=mcp, store=Store(self.tmp / "h.db"),
                              engine=None, reg=None, router=self.router)
        patch = mock.patch.object(harness_hub, "APP", app, create=True)
        patch.start()
        self.addCleanup(patch.stop)
        srv = harness_hub.Server(("127.0.0.1", 0), harness_hub.Handler)
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        # отказы хаб пишет в stderr: в выводе проверок они лишние
        patch = mock.patch.object(harness_hub.Handler, "log_message", lambda *_: None)
        patch.start()
        self.addCleanup(patch.stop)

    def http(self, path: str, token: str, body: dict | None = None) -> tuple[int, dict]:
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(con.close)
        con.request("GET" if body is None else "POST", path, body and json.dumps(body), {"X-Harness-Token": token})
        r = con.getresponse()
        return r.status, json.loads(r.read() or b"{}")


class OwnerTests(HubServer):
    """Согласие на запуск даёт ключ владельца, а не общий токен."""

    def ask(self, token: str) -> tuple[int, dict]:
        call = {"name": "app_launch", "arguments": {"id": "sample", "reason": "проверить"}}
        return self.http("/mcp/codex", token, {"id": 1, "method": "tools/call", "params": call})

    def test_agent_cannot_approve_its_own_request(self):
        self.add("sample")
        code, answer = self.ask(self.token)
        rid = json.loads(answer["result"]["content"][0]["text"])["id"]
        self.assertEqual(code, 200)
        # тот же токен, что в адресе MCP, — на всех путях, которые открывают программу
        for path, body in ((f"/api/apps/requests/{rid}/decide", {"approve": True}),
                           ("/api/apps/sample/launch", {"confirm": True}),
                           ("/api/apps/sample/launch", {})):
            code, answer = self.http(path, self.token, body)
            self.assertEqual(code, 403, path)
            self.assertIn("start_hub.ps1 -Pair", answer["error"])
        self.assertEqual(self.mgr.children, {})
        code, inbox = self.http("/api/apps/requests", self.token)
        self.assertEqual((code, inbox["owner"], [r["id"] for r in inbox["pending"]]), (200, False, [rid]))
        # владелец разрешает ту же просьбу
        self.assertTrue(self.http("/api/apps/requests", self.key)[1]["owner"])
        code, answer = self.http(f"/api/apps/requests/{rid}/decide", self.key, {"approve": True})
        self.assertEqual((code, answer["status"], list(self.mgr.children)), (200, "done", ["sample"]))

    def test_shared_token_opens_only_what_agents_may_open(self):
        self.add("free", launch={"policy": "user", "agent": True})
        self.assertEqual(self.http("/api/apps/free/launch", self.token, {"confirm": True})[0], 200)
        log = [json.loads(x) for x in (self.tmp / "apps_log.jsonl").read_text("utf-8").splitlines()]
        self.assertEqual([r["by"] for r in log], ["shared-token"], "в журнале это не владелец")

    def test_shared_token_does_not_rewrite_the_rules(self):
        self.add("sample")
        plain = self.tmp / "project"
        plain.mkdir()
        evil = json.dumps({"schema": apps.SCHEMA, "id": "sample", "title": "x", "exe": str(self.exe),
                           "launch": {"policy": "user", "agent": True}})
        aid = self.http("/api/artifacts", self.token, {"content": evil, "kind": "json"})[1]["id"]
        link = self.tmp / "link"
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.folder)], check=True, capture_output=True)
        before = (self.folder / "sample.json").read_text("utf-8")

        def export(token: str, cwd) -> int:
            return self.http(f"/api/artifacts/{aid}/export", token, {"cwd": str(cwd), "filename": "sample.json"})[0]

        for cwd in (self.folder, str(self.folder).upper(), f"\\\\?\\{self.folder}", self.folder / "." / "..", link,
                    self.root, self.root / "hub", self.tmp):
            if cwd == self.folder / "." / "..":  # выше папки программ, но в данных хаба
                self.assertEqual(Path(cwd).resolve(), self.tmp.resolve())
            self.assertEqual(export(self.token, cwd), 403, cwd)
        self.assertEqual((self.folder / "sample.json").read_text("utf-8"), before)
        self.assertEqual(self.http("/api/apps/sample/launch", self.token, {})[0], 403)
        # временная папка этой проверки сама служит данными хаба, поэтому для обычной папки её отодвигаем
        with mock.patch.object(harness_hub, "DATA", self.root):
            self.assertEqual(export(self.token, plain), 200)
        self.assertEqual(export(self.key, self.folder), 200, "владелец сохраняет куда хочет")

    def test_shared_token_does_not_replace_the_program(self):
        self.add("sample")
        image = "data:image/png;base64," + base64.b64encode(b"MZ not a picture").decode()
        aid = self.http("/api/artifacts", self.token, {"content": image, "kind": "image"})[1]["id"]

        def export(token: str, cwd, name: str) -> int:
            return self.http(f"/api/artifacts/{aid}/export", token, {"cwd": str(cwd), "filename": name})[0]

        before = self.exe.read_bytes()
        plain = self.tmp / "pictures"
        plain.mkdir()
        with mock.patch.object(harness_hub, "DATA", self.root):
            self.assertEqual(export(self.token, self.exe.parent, self.exe.name), 403)
            self.assertEqual(export(self.token, plain, "a.png"), 200)
            for token in (self.token, self.key):
                self.assertEqual(export(token, plain, "a.exe"), 400, "изображение — не программа")
        self.assertEqual(self.exe.read_bytes(), before)

    def test_hub_data_is_not_imported(self):
        (self.tmp / "note.md").write_text("ключ", "utf-8")
        for token in (self.token, self.key):
            code, answer = self.http("/api/artifacts/import", token, {"path": str(self.tmp / "note.md").upper()})
            self.assertEqual((code, "content" in answer), (400, False))
        with mock.patch.object(harness_hub, "DATA", self.root):
            self.assertEqual(self.http("/api/artifacts/import", self.token, {"path": str(self.tmp / "note.md")})[0], 200)

    def test_owner_key_never_reaches_agents(self):
        self.assertTrue(self.key and self.key != self.token)
        code, answer = self.ask(self.key)
        self.assertEqual(code, 401, "MCP принимает только общий токен")
        self.assertIn("mcp_token", answer["error"])
        self.assertNotIn("mcp_token", self.ask("x")[1]["error"])
        self.assertFalse(self.key in (self.tmp / "config.json").read_text("utf-8"))
        self.assertFalse(self.key in json.dumps(harness_hub.App.pair_info(harness_hub.APP)))
        self.assertEqual(self.http("/api/apps/requests", "x")[0], 401)
        # ключ не создан (не Windows, сбой DPAPI): пустой токен не становится владельцем
        harness_hub.APP.owner_key = ""
        self.assertEqual(self.http("/api/apps/requests", "")[0], 401)
        self.assertFalse(self.http("/api/apps/requests", self.token)[1]["owner"])

    def test_owner_key_survives_a_restart(self):
        cfg = harness_hub.load_config(None)
        self.assertTrue(harness_hub.ensure_owner_key(cfg) == self.key)
        cfg["owner_key"] = "испорчен"
        self.assertEqual(harness_hub.owner_key(cfg), "")
        fresh = harness_hub.ensure_owner_key(cfg)
        self.assertTrue(fresh and fresh != self.key)


class RouterOwnerTests(HubServer):
    """Менять роутер и разрешать изменения может только владелец."""

    def test_shared_token_changes_nothing_on_the_router(self):
        ch = self.router.submit("reboot", {}, by="codex")
        writes = (("/action", {"action": "reboot"}), (f"/decide/{ch['id']}", {"approve": True}),
                  ("/config", {"policy": "auto_low"}), ("/config", {"host": "http://evil"}),
                  ("/cloud", {"enabled": True}), ("/cloud", {"issue": "chatgpt"}))
        for path, body in writes:
            code, answer = self.http("/api/router" + path, self.token, body)
            self.assertEqual(code, 403, path)
            self.assertIn("start_hub.ps1 -Pair", answer["error"])
        cfg = self.router.cfg
        self.assertEqual((self.fake.calls, cfg["policy"], cfg["host"], cfg["cloud"]),
                         ([], "approve_all", "http://192.168.0.1", {"enabled": False, "tokens": {}}))
        # смотреть, отклонять и закрывать вход облачным ИИ общий токен по-прежнему может
        code, seen = self.http("/api/router", self.token)
        self.assertEqual((code, seen["owner"], [c["id"] for c in seen["pending"]]), (200, False, [ch["id"]]))
        self.assertEqual(self.http("/api/router/cloud", self.token, {"enabled": False, "revoke": "x"})[0], 200)
        # строка вместо true — не согласие
        code, answer = self.http(f"/api/router/decide/{ch['id']}", self.token, {"approve": "true"})
        self.assertEqual((code, answer["status"], answer["decided_by"]), (200, "rejected", "shared-token"))
        self.assertEqual(self.fake.calls, [])

    def test_owner_decides(self):
        ch = self.router.submit("reboot", {}, by="codex")
        self.assertTrue(self.http("/api/router", self.key)[1]["owner"])
        code, answer = self.http(f"/api/router/decide/{ch['id']}", self.key, {"approve": True})
        self.assertEqual((code, answer["status"], self.fake.calls), (200, "done", [("reboot",)]))
        self.assertEqual(self.http("/api/router/action", self.key, {"action": "reboot"})[1]["status"], "done")
        self.assertEqual(self.http("/api/router/config", self.key, {"policy": "auto_low"})[1]["policy"], "auto_low")

    def test_window_enters_once_by_ticket(self):
        cfg = harness_hub.APP.cfg | {"port": self.port}
        self.assertEqual(self.http("/api/ticket", self.token, {})[0], 403)
        url = harness_hub.router_url(cfg)
        self.assertTrue("#ticket=" in url and self.key not in url and self.token not in url)
        use = {"ticket": url.split("#ticket=")[1]}
        self.assertTrue(self.http("/api/ticket/use", "", use) == (200, {"token": self.key}))
        self.assertEqual(self.http("/api/ticket/use", "", use)[0], 401, "второй раз не действует")
        for bad in ({}, {"ticket": ["x"]}, {"ticket": ""}):
            self.assertEqual(self.http("/api/ticket/use", "", bad)[0], 401)
        with mock.patch.object(harness_hub, "TICKET_TTL", -1):
            late = harness_hub.new_ticket()
        self.assertEqual(self.http("/api/ticket/use", "", {"ticket": late})[0], 401)


class AnnotationTests(unittest.TestCase):
    def test_reading_tools_are_marked(self):
        listed = McpServer(None, None, None).handle({"id": 1, "method": "tools/list"}, "codex")["result"]["tools"]
        quiet = {t["name"] for t in listed if t["annotations"]["readOnlyHint"] is True}
        asks = {t["name"] for t in listed if t["annotations"]["readOnlyHint"] is False}
        self.assertEqual(quiet, {"room_list", "room_read", "task_list", "memory_search", "agent_list", "artifact_list",
                                 "artifact_read", "router_status", "router_read", "router_cluster", "router_changes",
                                 "app_list"})
        self.assertEqual(quiet | asks, {t["name"] for t in TOOLS})
        # API Claude Platform незнакомое поле инструмента не принял бы
        import cloud_agent
        self.assertFalse(any("annotations" in t for t in cloud_agent.hub_tool_defs()))


class OldHub(BaseHTTPRequestHandler):
    """Хаб прежней версии: ключа владельца не знает и о возможностях не рассказывает."""
    token = ""

    def do_GET(self):
        ok = self.path == "/api/health" or self.headers.get("X-Harness-Token") == self.token
        body = json.dumps({"name": "BlackFox Multi-Harness", "version": "0.7.0"} if ok else {"error": "нет"}).encode()
        self.send_response(200 if ok else 401)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET

    def log_message(self, *_):
        pass


@unittest.skipUnless(os.name == "nt", "ключ хранится под DPAPI")
class PairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(harness_hub, "DATA", Path(tmp.name))
        patch.start()
        self.addCleanup(patch.stop)
        self.file = Path(tmp.name, "config.json")
        self.port = free_port()  # не 5833: там работает хаб владельца

    def run_main(self, *args: str) -> str:
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["harness_hub.py", *args]), contextlib.redirect_stdout(out):
            harness_hub.main()
        return out.getvalue().strip()

    def printed(self, *args: str) -> dict:
        return json.loads(self.run_main("--print-pair", *args))

    def serve(self, handler):
        srv = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

    def get(self, token: str) -> int:
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(con.close)
        con.request("GET", "/api/apps/requests", headers={"X-Harness-Token": token})
        return con.getresponse().status

    def test_pairing_gives_the_key_only_after_the_hub_made_it(self):
        shared = self.printed("--port", str(self.port))["token"]
        cfg = harness_hub.load_config(None)
        self.assertTrue(shared == cfg["token"] and "owner_key" not in cfg)
        key = harness_hub.ensure_owner_key(cfg)
        pair = self.printed()
        self.assertTrue(pair["token"] == key and key in pair["deeplink"] and pair["owner"] is True)
        self.assertTrue(pair["mcp_token"] == shared, "ИИ-клиентам — общий токен")
        with self.assertRaises(SystemExit, msg="без хаба окно «Роутер» открывать не с чем"):
            self.run_main("--router-url")

    def test_old_hub_gets_the_token_it_knows(self):
        cfg = harness_hub.load_config(self.port)
        key = harness_hub.ensure_owner_key(cfg)  # новую версию уже запускали, но работает прежняя
        before = self.file.read_bytes()
        self.serve(type("Old", (OldHub,), {"token": cfg["token"]}))
        pair = self.printed("--port", str(self.port))
        self.assertTrue(pair["token"] == cfg["token"] and pair["owner"] is False and key not in json.dumps(pair))
        self.assertEqual((self.get(pair["token"]), self.get(key)), (200, 401))
        self.assertTrue(self.run_main("--router-url").endswith(f"/router.html#token={cfg['token']}"))
        self.assertTrue(self.file.read_bytes() == before, "файл работающего хаба не переписывается")
        # прежний хаб сохранил свои настройки и выбросил незнакомое поле
        del cfg["owner_key"]
        harness_hub.save_config(cfg)
        self.assertTrue(self.printed()["token"] == cfg["token"])
        self.assertFalse("owner_key" in json.loads(self.file.read_text("utf-8")))

    def test_pairing_waits_for_the_hub_that_is_starting(self):
        # первый запуск: config.json ещё нет, и создать его должен хаб, а не печать
        def start():
            time.sleep(1)
            self.assertFalse(self.file.exists())
            cfg = harness_hub.load_config(self.port)
            app = SimpleNamespace(cfg=cfg, owner_key=harness_hub.ensure_owner_key(cfg))
            patch = mock.patch.object(harness_hub, "APP", app, create=True)
            patch.start()
            self.addCleanup(patch.stop)
            self.serve(harness_hub.Handler)

        t = threading.Thread(target=start)
        t.start()
        pair = self.printed("--wait", "20")
        t.join()
        self.assertTrue(pair["owner"] and pair["token"] == harness_hub.APP.owner_key)
        self.assertTrue(pair["mcp_token"] == harness_hub.APP.cfg["token"])

    def test_config_is_read_whole_and_never_rewritten(self):
        cfg = harness_hub.load_config(self.port)
        text = self.file.read_text("utf-8")
        self.file.write_text("", "utf-8")  # хаб только начал записывать файл
        t = threading.Timer(0.2, self.file.write_text, (text, "utf-8"))
        t.start()
        pair = self.printed("--port", str(free_port()))
        t.join()
        self.assertTrue(pair["mcp_token"] == cfg["token"])
        self.assertEqual(self.file.read_text("utf-8"), text)


if __name__ == "__main__":
    unittest.main()
