"""Облачный агент Claude Platform: доступ к ПК, слияние инструментов и ход на поддельном клиенте.

python -m unittest discover -s tests
"""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))

import cloud_agent as ca  # noqa: E402
from adapters import Registry  # noqa: E402
from engine import Engine  # noqa: E402
from mcp_server import McpServer  # noqa: E402
from store import Store  # noqa: E402


class PcAccessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        Path(self.root, "proj").mkdir()
        Path(self.root, "proj", "a.py").write_text("x = 1\nprint(x)\n", "utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_paths_outside_roots_are_refused(self):
        acc = ca.PcAccess([os.path.join(self.root, "proj")], "full")
        with self.assertRaises(PermissionError):
            ca.run_pc_tool("pc_read_file", {"path": os.path.join(self.root, "secret.txt")}, acc)
        with self.assertRaises(PermissionError):
            ca.run_pc_tool("pc_read_file", {"path": os.path.join(self.root, "proj", "..", "x")}, acc)

    def test_levels(self):
        acc = ca.PcAccess([self.root], "read")
        self.assertIn("print(x)", ca.run_pc_tool("pc_read_file", {"path": os.path.join(self.root, "proj", "a.py")}, acc))
        with self.assertRaises(PermissionError):
            ca.run_pc_tool("pc_write_file", {"path": os.path.join(self.root, "b.txt"), "content": "1"}, acc)
        acc = ca.PcAccess([self.root], "edit")
        ca.run_pc_tool("pc_write_file", {"path": os.path.join(self.root, "new", "b.txt"), "content": "hi"}, acc)
        self.assertEqual(Path(self.root, "new", "b.txt").read_text("utf-8"), "hi")
        with self.assertRaises(PermissionError):
            ca.run_pc_tool("pc_run", {"command": "echo 1"}, acc)

    def test_edit_needs_unique_match(self):
        acc = ca.PcAccess([self.root], "edit")
        f = os.path.join(self.root, "proj", "a.py")
        with self.assertRaises(ValueError):
            ca.run_pc_tool("pc_edit_file", {"path": f, "old_text": "x", "new_text": "y"}, acc)
        ca.run_pc_tool("pc_edit_file", {"path": f, "old_text": "x = 1", "new_text": "x = 2"}, acc)
        self.assertIn("x = 2", Path(f).read_text("utf-8"))

    def test_search_and_projects(self):
        acc = ca.PcAccess([self.root], "read")
        self.assertIn("a.py:2", ca.run_pc_tool("pc_search", {"path": self.root, "pattern": "print", "glob": "*.py"}, acc))
        self.assertIn("proj", ca.run_pc_tool("pc_projects", {}, acc))

    def test_run_command(self):
        acc = ca.PcAccess([self.root], "full")
        out = ca.run_pc_tool("pc_run", {"command": "Write-Output bf-ok", "cwd": self.root}, acc)
        self.assertIn("bf-ok", out)
        self.assertIn("[код 0]", out)


class ToolsTest(unittest.TestCase):
    def test_merge_keeps_agent_tools_and_hub_wins(self):
        agent = [{"type": "agent_toolset_20260401"}, {"type": "custom", "name": "pc_run", "input_schema": {}},
                 {"type": "custom", "name": "mine", "input_schema": {}}]
        merged = ca.merge_tools(agent, ca.hub_tool_defs())
        names = [t.get("name") for t in merged if t.get("type") == "custom"]
        self.assertEqual(names.count("pc_run"), 1)
        self.assertIn("mine", names)
        self.assertEqual(merged[0]["type"], "agent_toolset_20260401")
        self.assertIn("agent_ask", names)
        self.assertFalse([n for n in names if n.startswith("router_")])

    def test_manifest_is_loaded_as_cloud_client(self):
        ad = Registry().get("claude-platform")
        self.assertTrue(ad.cloud)
        self.assertEqual(ad.with_autonomy({}, "full", False)["pc_access"], "full")
        self.assertEqual(ad.with_autonomy({"pc_access": "read"}, "full", False)["pc_access"], "read")


# ------------------------------------------------------------------ поддельный клиент Claude Platform

class FakeStream:
    def __init__(self, fake):
        self.fake = fake

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        while True:
            ev = self.fake.out.get(timeout=10)
            yield ev


class FakeClient:
    """Отвечает на user.message вызовом pc_read_file, после результата — текстом и idle."""

    def __init__(self, target_file):
        import queue
        self.out = queue.Queue()
        self.sent = []
        self.target = target_file
        events = NS(stream=lambda sid: FakeStream(self), send=self._send, list=lambda *a, **k: [])
        self.beta = NS(
            sessions=NS(events=events, create=self._create, retrieve=lambda sid: NS(status="idle", archived_at=None)),
            agents=NS(retrieve=lambda aid: NS(id=aid, version=3, tools=[{"type": "agent_toolset_20260401"}])),
        )
        self.created = None

    def _create(self, **kw):
        self.created = kw
        return NS(id="sesn_fake")

    def _send(self, sid, events):
        for ev in events:
            self.sent.append(ev)
            if ev["type"] == "user.message":
                self.out.put(NS(id="e1", type="agent.custom_tool_use", name="pc_read_file",
                                input={"path": self.target}, evaluated_permission="allow"))
            elif ev["type"] == "user.custom_tool_result":
                self.out.put(NS(id="e2", type="agent.message", content=[NS(type="text", text="Файл прочитан: x = 1")]))
                self.out.put(NS(id="e3", type="session.status_idle", stop_reason=NS(type="end_turn")))


class CloudTurnTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self.tmp.name, "proj")
        self.proj.mkdir()
        (self.proj / "a.py").write_text("x = 1\n", "utf-8")
        self.store = Store(Path(self.tmp.name, "h.db"))
        self.reg = Registry()
        self.eng = Engine(self.store, self.reg, {"default_cwd": str(self.proj), "workspaces": [], "autonomy": "off",
                                                 "port": 1, "token": "t"})
        self.eng.cloud.mcp = McpServer(self.store, self.eng, self.reg)
        self.cfg = mock.patch.object(ca, "load_config", return_value={
            "agent_id": "agent_x", "environment_id": "env_x", "project_roots": []})
        self.cfg.start()

    def tearDown(self):
        self.cfg.stop()
        self.store.db.close()
        self.tmp.cleanup()

    def test_turn_runs_pc_tool_on_this_pc(self):
        fake = FakeClient(str(self.proj / "a.py"))
        with mock.patch.object(ca.CloudAgent, "client", return_value=fake):
            s = self.store.create_session("claude-platform", str(self.proj), "t", {})
            answer = self.eng.run_turn(s["id"], "прочитай a.py", scope=f"s:{s['id']}")
        self.assertEqual(answer, "Файл прочитан: x = 1")
        res = [e for e in fake.sent if e["type"] == "user.custom_tool_result"]
        self.assertEqual(len(res), 1)
        self.assertIn("x = 1", res[0]["content"][0]["text"])
        self.assertFalse(res[0]["is_error"])
        kinds = [e["type"] for e in fake.sent]
        self.assertEqual(kinds[:2], ["system.message", "user.message"])
        over = fake.created["agent"]
        self.assertEqual(over["type"], "agent_with_overrides")
        self.assertEqual(over["tools"][0]["type"], "agent_toolset_20260401")
        self.assertEqual(fake.created["async_tools"], {"type": "enabled"})
        s2 = self.store.session(s["id"])
        self.assertEqual(s2["native_id"], "sesn_fake")
        self.assertEqual(s2["status"], "idle")


if __name__ == "__main__":
    unittest.main()
