"""Разбор вывода клиентов на строках, снятых с настоящих CLI (декабрь 2026).

python -m unittest discover -s tests
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))

from adapters import Registry, StreamParser, _walk  # noqa: E402
from store import Store  # noqa: E402

REG = Registry()


def run(adapter_id: str, lines: list[str]) -> list[dict]:
    p = REG.get(adapter_id).parser()
    out = []
    for ln in lines:
        out += p.feed(ln)
    return out


def kinds(evs, kind):
    return [e for e in evs if e["kind"] == kind]


class Paths(unittest.TestCase):
    def test_filter_and_star(self):
        obj = {"m": {"content": [{"type": "text", "text": "a"}, {"type": "tool_use", "name": "Bash"}]}}
        self.assertEqual(_walk(obj, "m.content[type=text].text"), ["a"])
        self.assertEqual(_walk(obj, "m.content[*].type"), ["text", "tool_use"])
        self.assertEqual(_walk(obj, "m.content[1].name"), ["Bash"])


class Parsers(unittest.TestCase):
    def test_claude(self):
        evs = run("claude", [
            json.dumps({"type": "system", "subtype": "init", "session_id": "S1"}),
            json.dumps({"type": "assistant", "message": {"content": [
                {"type": "text", "text": "Смотрю"}, {"type": "tool_use", "name": "Read", "input": {"file": "a"}}]}}),
            json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "готово", "session_id": "S1"}),
        ])
        self.assertEqual(kinds(evs, "session")[0]["id"], "S1")
        self.assertEqual(kinds(evs, "text")[0]["text"], "Смотрю")
        self.assertEqual(kinds(evs, "tool")[0]["name"], "Read")
        self.assertEqual(kinds(evs, "final")[0]["text"], "готово")
        self.assertFalse(kinds(evs, "error"))

    def test_claude_error(self):
        evs = run("claude", [json.dumps({"type": "result", "is_error": True, "result": "лимит"})])
        self.assertEqual(kinds(evs, "error")[0]["text"], "лимит")

    def test_codex(self):
        evs = run("codex", [
            '{"type":"thread.started","thread_id":"01a2"}',
            '{"type":"item.completed","item":{"id":"item_0","type":"error","message":"Model metadata not found"}}',
            '{"type":"item.completed","item":{"id":"item_1","type":"mcp_tool_call","server":"blackfox-harness","tool":"memory_save","arguments":{"key":"codex"}}}',
            '{"type":"item.completed","item":{"id":"item_2","type":"agent_message","text":"ok"}}',
            '{"type":"turn.failed","error":{"message":"model not supported"}}',
        ])
        self.assertEqual(kinds(evs, "session")[0]["id"], "01a2")
        self.assertEqual(kinds(evs, "tool")[0]["name"], "memory_save")
        self.assertEqual(kinds(evs, "text")[0]["text"], "ok")
        self.assertEqual(kinds(evs, "error")[0]["text"], "model not supported")
        self.assertEqual(len(kinds(evs, "thinking")), 1)  # предупреждение не считается ошибкой хода

    def test_antigravity(self):
        evs = run("antigravity", [
            '{"event":"init","conversation_id":"C9","init":{"cwd":"x"}}',
            '{"event":"step_update","step_update":{"step_index":0,"state":"DONE","step_type":"user_input"}}',
            '{"event":"step_update","step_update":{"step_index":2,"state":"ACTIVE","step_type":"agent_response","text_delta":"ok"}}',
            '{"event":"step_update","step_update":{"step_index":2,"state":"DONE","step_type":"agent_response","text_delta":"\\n"}}',
            '{"event":"result","result":{"conversation_id":"C9","status":"SUCCESS","response":"ok\\n"}}',
        ])
        self.assertEqual(kinds(evs, "session")[0]["id"], "C9")
        self.assertEqual("".join(e["text"] for e in kinds(evs, "text")), "ok\n")
        self.assertTrue(all(e["delta"] for e in kinds(evs, "text")))
        self.assertFalse(kinds(evs, "tool"))  # служебные шаги не выдаются за инструменты
        self.assertEqual(kinds(evs, "final")[0]["text"], "ok\n")

    def test_mistral(self):
        evs = run("mistral", [
            '{"id":"u1","sessionId":"V1","type":"message","role":"user","content":[{"type":"text","text":"hi"}]}',
            '{"id":"r1","sessionId":"V1","type":"reasoning","text":"думаю"}',
            '{"id":"a1","sessionId":"V1","type":"message","role":"assistant","content":[{"type":"text","text":"ok"}]}',
        ])
        self.assertEqual({e["id"] for e in kinds(evs, "session")}, {"V1"})
        self.assertEqual([e["text"] for e in kinds(evs, "text")], ["ok"])  # реплика пользователя не дублируется
        self.assertEqual(kinds(evs, "thinking")[0]["text"], "думаю")

    def test_bfcode(self):
        evs = run("bfcode", [
            '{"id":"s-1","type":"session"}',
            '{"text":"обдумываю","type":"thinking"}',
            '{"delta":"Прочитаю.","type":"text"}',
            '{"id":1,"input":"a.txt","name":"read","type":"tool"}',
            '{"id":1,"ms":0,"name":"read","ok":true,"text":"x = 1","type":"tool_result"}',
            '{"action":"edit","path":"a.txt","type":"file_change"}',
            '{"limit":8192,"type":"context","used":900}',
            '{"id":2,"input":"echo hi","name":"shell","type":"tool"}',
            '{"tool":"shell","type":"denied"}',
            '{"type":"usage","usage":{"completion_tokens":2,"prompt_tokens":10,"tool_calls":2}}',
            '{"text":"Отклонено","type":"final"}',
            '{"message":"Сервер модели не отвечает","type":"error"}',
        ])
        self.assertEqual(kinds(evs, "session")[0]["id"], "s-1")
        self.assertEqual(kinds(evs, "text"), [{"kind": "text", "text": "Прочитаю.", "delta": True}])
        self.assertEqual([(e["name"], e["text"]) for e in kinds(evs, "tool")], [("read", "a.txt"), ("shell", "echo hi")])
        self.assertEqual(kinds(evs, "denied")[0]["tools"], ["shell"])
        self.assertEqual(kinds(evs, "usage")[0]["data"]["prompt_tokens"], 10)
        self.assertEqual(kinds(evs, "final")[0]["text"], "Отклонено")
        self.assertEqual(kinds(evs, "error")[0]["text"], "Сервер модели не отвечает")

    def test_non_json_is_log(self):
        self.assertEqual(StreamParser({"format": "jsonl"}).feed("WARNING: x")[0]["kind"], "log")


class Commands(unittest.TestCase):
    def test_resume_and_options(self):
        a = REG.get("claude")
        argv, stdin = a.build_turn(prompt="привет", native_id="S1", options={"permission": "plan"},
                                   cwd=".", prompt_file="p.md")
        self.assertIn("--resume", argv)
        self.assertEqual(argv[argv.index("--resume") + 1], "S1")
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "plan")
        self.assertEqual(stdin, "привет".encode())

    def test_codex_resume_order(self):
        argv, _ = REG.get("codex").build_turn(prompt="x", native_id="T1", options={}, cwd=".", prompt_file="p")
        i = argv.index("resume")
        self.assertEqual(argv[i + 1:], ["T1", "-"])
        self.assertIn("-m", argv[:i])  # модель по умолчанию из манифеста

    def test_mistral_prompt_file(self):
        argv, stdin = REG.get("mistral").build_turn(prompt="x", native_id=None, options={}, cwd=".", prompt_file="P.md")
        self.assertEqual(argv[argv.index("--prompt-file") + 1], "P.md")
        self.assertIsNone(stdin)

    def test_bfcode_is_found_by_variable_and_resumes(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "bfcode.exe"
            exe.write_bytes(b"")
            exe.chmod(0o755)
            with mock.patch.dict(os.environ, {"BFCODE_EXE": str(exe)}):
                a = Registry().get("bfcode")
                self.assertEqual(Path(a.binary()), exe)
            new, stdin = a.build_turn(prompt="x", native_id=None, options={}, cwd="W", prompt_file="P.md")
            old, _ = a.build_turn(prompt="x", native_id="s-1", options={"effort": "high"}, cwd="W", prompt_file="P.md")
        self.assertIsNone(stdin)
        self.assertEqual(new[1:], ["--root", "W", "--prompt-file", "P.md", "--output", "jsonl", "--no-input",
                                   "--permission", "auto-edit"])
        self.assertEqual(old[old.index("--resume") + 1], "s-1")
        self.assertEqual(old[old.index("--effort") + 1], "high")

    def test_every_manifest_is_complete(self):
        for a in REG.all():
            if a.cloud:  # облачному агенту командная строка не нужна
                continue
            with self.subTest(a.id):
                self.assertIn("new", a.m["turn"])
                self.assertIn("resume", a.m["turn"])
                self.assertIn("{native_id}", a.m["turn"]["resume"])
                self.assertIn(a.m["parser"]["format"], ("jsonl", "text"))


class Autonomy(unittest.TestCase):
    def test_levels_map_to_client_flags(self):
        want = {"claude": ("bypassPermissions", "auto"), "antigravity": ("--dangerously-skip-permissions", "auto"),
                "mistral": ("auto-approve", "smart-approve")}
        for aid, (full, auto) in want.items():
            a = REG.get(aid)
            self.assertIn(full, a.option_args(a.with_autonomy({}, "full", False)))
            self.assertIn(auto, a.option_args(a.with_autonomy({}, "auto", False)))
        c = REG.get("codex")
        self.assertIn("--dangerously-bypass-approvals-and-sandbox", c.option_args(c.with_autonomy({}, "full", False)))
        self.assertIn("--approve-for-me", c.option_args(c.with_autonomy({}, "auto", False)))

    def test_global_switch_keeps_plan_and_off_changes_nothing(self):
        a = REG.get("claude")
        self.assertEqual(a.with_autonomy({"permission": "plan"}, "full", False)["permission"], "plan")
        self.assertEqual(a.with_autonomy({"permission": "plan"}, "full", True)["permission"], "bypass")
        self.assertEqual(a.with_autonomy({"permission": "acceptEdits"}, "off", False)["permission"], "acceptEdits")

    def test_bfcode_full_is_auto_not_bypass(self):
        a = REG.get("bfcode")
        for level in ("auto", "full"):
            args = a.option_args(a.with_autonomy({"permission": "ask"}, level, True))
            self.assertEqual(args, ["--permission", "auto"])
        self.assertEqual(a.with_autonomy({"permission": "plan"}, "full", False)["permission"], "plan")
        self.assertNotIn("bypass", json.dumps(a.m))

    def test_claude_reports_denied_tools(self):
        evs = run("claude", [json.dumps({"type": "result", "is_error": False, "result": "x",
                                         "permission_denials": [{"tool_name": "Bash"}, {"tool_name": "Bash"}]})])
        self.assertEqual(kinds(evs, "denied")[0]["tools"], ["Bash"])


class Memory(unittest.TestCase):
    def test_key_overwrites_and_search(self):
        with tempfile.TemporaryDirectory() as d:
            st = Store(Path(d) / "t.db")
            st.memory_save("первое", key="k")
            st.memory_save("второе", key="k", room_id="r_1")
            self.assertEqual([m["text"] for m in st.memory_search("")], ["второе"])
            self.assertEqual(len(st.memory_search("втор")), 1)
            st.db.close()


if __name__ == "__main__":
    unittest.main()
