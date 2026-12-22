import dataclasses
import json
import sys
import tempfile
import unittest
from ipaddress import IPv4Address
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "hub"))

import router  # noqa: E402
from mcp_server import McpServer  # noqa: E402


@dataclasses.dataclass
class Dev:
    _macaddr: str
    _ipaddr: IPv4Address
    hostname: str
    type: str = "wired"


@dataclasses.dataclass
class Resv:
    _macaddr: str
    _ipaddr: IPv4Address
    hostname: str
    enabled: bool = True


class Fake:
    """Поддельный клиент tplinkrouterc6u: таблица резервирований в памяти."""

    def __init__(self):
        self.resv = [Resv("AA-BB-CC-00-00-01", IPv4Address("192.168.0.10"), "pc-3060")]
        self.devs = [Dev("AA-BB-CC-00-00-01", IPv4Address("192.168.0.10"), "pc"),
                     Dev("AA-BB-CC-00-00-02", IPv4Address("192.168.0.77"), "mac")]
        self.calls = []

    def get_status(self):
        @dataclasses.dataclass
        class St:
            cpu_usage: float = 0.1
            devices: list = None
        return St(devices=self.devs)

    def get_firmware(self):
        return {"model": "BE3600"}

    def get_ipv4_reservations(self):
        return list(self.resv)

    def add_ipv4_reservation(self, mac, ip, comment="", enable=True):
        self.calls.append(("add", mac, ip))
        self.resv.append(Resv(mac, IPv4Address(ip), comment))

    def reboot(self):
        self.calls.append(("reboot",))

    def request(self, path, data):
        self.calls.append((path, data))
        return {}


class RouterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.m = router.RouterManager(Path(self.tmp.name))
        self.fake = Fake()
        self.m.client = self.fake

    def tearDown(self):
        self.tmp.cleanup()

    def test_plain_strips_private_fields(self):
        d = router.plain(self.fake.devs[0])
        self.assertEqual(d["macaddr"], "AA-BB-CC-00-00-01")
        self.assertEqual(d["ipaddr"], "192.168.0.10")

    def test_ai_change_waits_for_approval(self):
        ch = self.m.submit("reservation_add", {"mac": "aa:bb:cc:00:00:02", "ip": "192.168.0.11"}, by="claude",
                           reason="узел mac")
        self.assertEqual(ch["status"], "pending")
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(ch["params"]["mac"], "AA-BB-CC-00-00-02")
        done = self.m.decide(ch["id"], True)
        self.assertEqual(done["status"], "done")
        self.assertEqual(self.fake.calls, [("add", "AA-BB-CC-00-00-02", "192.168.0.11")])
        self.assertEqual(len(done["before"]), 1)  # снимок таблицы до изменения
        with self.assertRaises(ValueError):
            self.m.decide(ch["id"], True)  # второй раз не выполняется

    def test_reject(self):
        ch = self.m.submit("reboot", {}, by="codex")
        self.assertEqual(self.m.decide(ch["id"], False)["status"], "rejected")
        self.assertEqual(self.fake.calls, [])

    def test_policy_auto_low_only_low_risk(self):
        self.m.cfg["policy"] = "auto_low"
        low = self.m.submit("reservation_add", {"mac": "AA-BB-CC-00-00-03", "ip": "192.168.0.12"}, by="claude")
        high = self.m.submit("reboot", {}, by="claude")
        self.assertEqual(low["status"], "done")
        self.assertEqual(high["status"], "pending")

    def test_human_runs_immediately(self):
        ch = self.m.submit("reboot", {}, by="user", human=True)
        self.assertEqual(ch["status"], "done")
        self.assertEqual(self.fake.calls, [("reboot",)])

    def test_validation(self):
        with self.assertRaises(ValueError):
            self.m.submit("reservation_add", {"mac": "zz", "ip": "192.168.0.11"}, by="x")
        with self.assertRaises(ValueError):
            self.m.submit("reservation_add", {"mac": "AA-BB-CC-00-00-02"}, by="x")
        with self.assertRaises(ValueError):
            self.m.submit("reservation_add", {"mac": "AA-BB-CC-00-00-02", "ip": "1.2.3.4", "evil": 1}, by="x")
        with self.assertRaises(ValueError):
            self.m.submit("format_flash", {}, by="x")
        with self.assertRaises(ValueError):
            self.m.raw_read("admin/system?form=reboot", "operation=write")

    def test_raw_read_cannot_smuggle_a_write(self):
        for data in ("operation=write&operation=read", "operation=read&operation=write", "op%65ration=write&operation=read",
                     "operation=read&Operation=write", "x=1", "operation=read%26operation=write", "operation=read;x"):
            with self.assertRaises(ValueError, msg=data):
                self.m.raw_read("admin/system?form=reboot", data)
        self.assertEqual(self.fake.calls, [])
        # роутер делит строку и по «;»: до него она доходит уже закодированной
        self.m.raw_read("admin/system?form=x", "a=1;operation=write&operation=load")
        self.assertEqual(self.fake.calls, [("admin/system?form=x", "a=1%3Boperation%3Dwrite&operation=load")])

    def test_cluster_diff(self):
        self.m.set_nodes([{"mac": "aa:bb:cc:00:00:01", "name": "pc-3060", "role": "gpu", "ip": "192.168.0.10"},
                          {"mac": "AA-BB-CC-00-00-02", "name": "macbook", "role": "mobile", "ip": "192.168.0.20"}])
        c = self.m.cluster()
        self.assertEqual([n["online"] for n in c["nodes"]], [True, True])
        self.assertNotIn("needs", c["nodes"][0])
        self.assertEqual(c["todo"], [{"action": "reservation_add",
                                      "params": {"mac": "AA-BB-CC-00-00-02", "ip": "192.168.0.20",
                                                 "comment": "macbook"}}])

    def test_password_never_in_public_config(self):
        self.m.cfg["password"] = "sealed-blob"
        self.assertNotIn("sealed-blob", json.dumps(self.m.overview(), ensure_ascii=False))

    @unittest.skipUnless(sys.platform == "win32", "DPAPI только в Windows")
    def test_dpapi_roundtrip(self):
        s = router.seal("пароль-123")
        self.assertNotIn("пароль", s)
        self.assertEqual(router.unseal(s), "пароль-123")

    def test_mcp_propose_is_pending(self):
        mcp = McpServer(None, None, None)
        mcp.router = self.m
        res = mcp.call("router_propose", {"action": "reboot", "reason": "тест"}, "claude")
        self.assertFalse(res["isError"])
        self.assertIn('"pending"', res["content"][0]["text"])
        self.assertEqual(self.fake.calls, [])
        names = [t["name"] for t in __import__("mcp_server").TOOLS]
        self.assertIn("router_read", names)


    def test_cloud_tokens(self):
        r = self.m.cloud_config(issue="ChatGPT")
        self.assertEqual(r["client"], "chatgpt")
        tok = r["token"]
        self.assertNotIn(tok, json.dumps(self.m.cfg))  # хранится только хеш
        self.assertEqual(self.m.cloud_client(tok), "")  # вход выключен
        self.m.cloud_config(enabled=True)
        self.assertEqual(self.m.cloud_client(tok), "chatgpt")
        self.assertEqual(self.m.cloud_client(tok + "x"), "")
        self.m.cloud_config(revoke="chatgpt")
        self.assertEqual(self.m.cloud_client(tok), "")

    def test_cloud_always_needs_approval(self):
        self.m.cfg["policy"] = "auto_low"
        mcp = McpServer(None, None, None)
        mcp.router = self.m
        res = mcp.call("router_propose", {"action": "reservation_add", "reason": "r",
                                          "params": {"mac": "AA-BB-CC-00-00-05", "ip": "192.168.0.15"}}, "cloud:chatgpt")
        self.assertIn('"pending"', res["content"][0]["text"])
        self.assertEqual(self.fake.calls, [])

    def test_router_only_scope(self):
        mcp = McpServer(None, None, None)
        mcp.router = self.m
        tools = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, "cloud:x", router_only=True)
        names = {t["name"] for t in tools["result"]["tools"]}
        self.assertTrue(names and all(n.startswith("router_") for n in names))
        res = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                          "params": {"name": "agent_ask", "arguments": {"agent": "codex", "prompt": "x"}}},
                         "cloud:x", router_only=True)
        self.assertTrue(res["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
