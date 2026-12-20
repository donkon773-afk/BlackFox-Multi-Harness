"""Тесты подсистемы артефактов: определение типов, автоизвлечение, версии, diff и MCP-инструменты."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))

from adapters import Registry  # noqa: E402
from artifacts import detect_kind, extract_artifacts, make_diff, read_artifact_file  # noqa: E402
from engine import Engine  # noqa: E402
from mcp_server import McpServer  # noqa: E402
from store import Store  # noqa: E402


class ArtifactDetection(unittest.TestCase):
    def test_detects_rich_kinds(self):
        self.assertEqual(detect_kind("html", "<html><body>Hi</body></html>")[0], "html")
        self.assertEqual(detect_kind("", "<svg viewBox='0 0 10 10'></svg>")[0], "svg")
        self.assertEqual(detect_kind("mermaid", "flowchart TD\nA-->B")[0], "mermaid")
        self.assertEqual(detect_kind("diff", "--- a\n+++ b\n@@ -1 +1 @@\n-old\n+new")[0], "diff")
        self.assertEqual(detect_kind("json", '{"ok": true}')[0], "json")
        self.assertEqual(detect_kind("", "# Plan", "implementation_plan.md")[0], "plan")
        self.assertEqual(detect_kind("python", "def f():\n    return 1\n"), ("code", "python"))

    def test_extract_tags_and_fences(self):
        reply = """Вот веб-виджет и тег:
<antArtifact title="Карточка статуса" type="text/html">
<!doctype html>
<html><body><h1>Status</h1></body></html>
</antArtifact>

```svg
<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/></svg>
```

```python helper.py
def a():
    return 1
def b():
    return 2
def c():
    return 3
def d():
    return 4
def e():
    return 5
```
"""
        items = extract_artifacts(reply, min_code_lines=8)
        kinds = [x["kind"] for x in items]
        self.assertEqual(kinds, ["html", "svg", "code"])
        self.assertEqual(items[0]["title"], "Карточка статуса")
        self.assertEqual(items[2]["title"], "helper.py")


class ArtifactStoreAndMcp(unittest.TestCase):
    def test_crud_versioning_and_diff(self):
        with tempfile.TemporaryDirectory() as d:
            st = Store(Path(d) / "t.db")
            a1 = st.artifact_save("Widget", "<h1>v1</h1>", kind="html", language="html", source_agent="claude", scope="s:1")
            self.assertEqual(a1["version"], 1)
            a2 = st.artifact_save("Widget", "<h1>v2</h1>\n<p>better</p>", kind="html", language="html",
                                  source_agent="codex", artifact_id=a1["id"], note="правка codex")
            self.assertEqual(a2["version"], 2)
            vers = st.artifact_versions(a1["id"])
            self.assertEqual([v["version"] for v in vers], [2, 1])

            v1 = st.artifact_version_content(a1["id"], 1)
            diff = make_diff(v1["content"], a2["content"], "v1", "v2")
            self.assertFalse(diff["identical"])
            self.assertEqual(diff["added"], 2)
            self.assertEqual(diff["removed"], 1)

            by_codex = st.artifacts(agent="codex")
            self.assertEqual(len(by_codex), 1)
            st.artifact_delete(a1["id"])
            self.assertIsNone(st.artifact(a1["id"]))
            st.db.close()

    def test_mcp_artifact_tools(self):
        with tempfile.TemporaryDirectory() as d:
            st = Store(Path(d) / "t.db")
            reg = Registry()
            eng = Engine(st, reg, {"default_cwd": d, "autonomy": "off"})
            mcp = McpServer(st, eng, reg)

            res = mcp.call("artifact_save", {"title": "Схема", "content": "flowchart LR\nA-->B", "kind": "mermaid"}, "antigravity")
            self.assertFalse(res["isError"])
            saved = json.loads(res["content"][0]["text"])
            self.assertEqual(saved["kind"], "mermaid")

            lst = mcp.call("artifact_list", {"agent": "antigravity"}, "claude")
            items = json.loads(lst["content"][0]["text"])
            self.assertEqual(len(items), 1)

            rd = mcp.call("artifact_read", {"id": saved["id"]}, "claude")
            full = json.loads(rd["content"][0]["text"])
            self.assertIn("flowchart LR", full["content"])
            st.db.close()

    def test_read_local_artifact_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "diagram.svg"
            p.write_text("<svg viewBox='0 0 10 10'></svg>", "utf-8")
            info = read_artifact_file(str(p))
            self.assertEqual(info["kind"], "svg")
            self.assertEqual(info["title"], "diagram.svg")


if __name__ == "__main__":
    unittest.main()
