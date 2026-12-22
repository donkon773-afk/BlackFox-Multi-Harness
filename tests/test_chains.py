"""Цепочки, ветки, ход вне очереди, таймеры и правка сообщений в совместных комнатах.

python -m unittest discover -s tests
"""
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))

import chains as ch  # noqa: E402
from adapters import Registry  # noqa: E402
from engine import Engine  # noqa: E402
from store import Store  # noqa: E402


class NormalizeTest(unittest.TestCase):
    def test_chain_validation(self):
        spec = ch.normalize_chain({"lanes": [{"steps": [{"agents": ["claude"], "text": "x"}, {"agents": []}]},
                                             {"name": "B", "steps": [{"delay_min": 1}, {"agents": ["codex"]}]}]},
                                  ["claude", "codex"])
        self.assertEqual([ln["name"] for ln in spec["lanes"]], ["A", "B"])
        self.assertEqual(len(spec["lanes"][0]["steps"]), 1)  # пустой шаг убран
        with self.assertRaises(ValueError):
            ch.normalize_chain({"lanes": [{"steps": [{"agents": ["gemini"]}]}]}, ["claude"])
        with self.assertRaises(ValueError):
            ch.normalize_chain({"lanes": [{"steps": [{"agents": ["claude"], "at": "25:99"}]}]}, ["claude"])

    def test_at_and_repeat(self):
        now = datetime(2026, 12, 20, 10, 0).timestamp()
        self.assertEqual(datetime.fromtimestamp(ch.at_to_ts("09:30", now)).day, 21)  # уже прошло → завтра
        self.assertEqual(datetime.fromtimestamp(ch.at_to_ts("11:15", now)).hour, 11)
        spec = ch.normalize_timer({"agents": ["claude"], "start": {"delay_min": 5}, "every_min": 30, "times": 2},
                                  ["claude"], False)
        self.assertEqual(ch.next_fire(spec, now, 1, now), now + 1800)
        self.assertIsNone(ch.next_fire(spec, now, 2, now))
        one = ch.normalize_timer({"agents": ["claude"], "start": {"at": "11:15"}}, ["claude"], False)
        self.assertIsNone(ch.next_fire(one, now, 1, now))
        with self.assertRaises(ValueError):
            ch.normalize_timer({"use_chain": True}, ["claude"], False)


class RoomTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.st = Store(Path(self.tmp.name, "h.db"))
        self.eng = Engine(self.st, Registry(), {"default_cwd": self.tmp.name, "workspaces": [], "autonomy": "off",
                                                "port": 1, "token": "t"})
        self.calls = []
        self.lock = threading.Lock()

        def fake_turn(sid, prompt, *, scope, display_agent=None):
            with self.lock:
                self.calls.append((display_agent, time.time(), prompt))
            time.sleep(0.15)
            self.st.add_event(scope, "assistant", f"ответ {display_agent}", agent=display_agent)
            return "ok"
        self.eng.run_turn = fake_turn
        self.room = self.st.create_room("t", self.tmp.name, "round", ["claude", "codex", "mistral"],
                                        {"roles": {"codex": "будь критиком"}})

    def tearDown(self):
        self.st.db.close()
        self.tmp.cleanup()

    def wait_idle(self, rid, limit=10):
        end = time.time() + limit
        time.sleep(0.05)
        while time.time() < end and (self.eng.room_jobs.get(rid) or self.st.room(rid)["status"] == "running"):
            time.sleep(0.05)

    def test_two_lanes_run_together_and_steps_in_order(self):
        rid = self.room["id"]
        self.eng.run_chain(rid, {"lanes": [
            {"name": "A", "steps": [{"agents": ["claude"]}, {"agents": ["codex"], "text": "проверь"}]},
            {"name": "B", "steps": [{"agents": ["mistral"]}]}]})
        who = [c[0] for c in self.calls]
        self.assertLess(who.index("claude"), who.index("codex"))
        t = {c[0]: c[1] for c in self.calls}
        self.assertLess(abs(t["claude"] - t["mistral"]), 0.15)  # ветки A и B одновременно: вторая не ждала конца шага первой
        codex_prompt = next(c[2] for c in self.calls if c[0] == "codex")
        self.assertIn("проверь", codex_prompt)
        self.assertIn("будь критиком", codex_prompt)          # указание участнику
        self.assertIn("ветке «A»", codex_prompt)

    def test_pause_between_steps(self):
        rid = self.room["id"]
        t0 = time.time()
        self.eng.run_chain(rid, {"lanes": [{"steps": [{"delay_min": 0.01}, {"agents": ["claude"]}]}]})
        self.assertGreaterEqual(self.calls[0][1] - t0, 0.55)

    def test_turn_now_and_stop(self):
        rid = self.room["id"]
        self.eng.room_turn_now(rid, ["mistral", "claude"], "срочно")
        self.wait_idle(rid)
        self.assertEqual(sorted(c[0] for c in self.calls), ["claude", "mistral"])
        self.assertEqual(self.st.room(rid)["status"], "idle")
        with self.assertRaises(ValueError):
            self.eng.room_turn_now(rid, ["gemini"])

    def test_timer_fires_and_repeats(self):
        rid = self.room["id"]
        t = self.eng.add_timer(rid, {"agents": ["codex"], "text": "пинок", "start": {"delay_min": 0},
                                     "every_min": 10, "times": 2})
        self.assertEqual(self.eng.fire_due_timers(time.time() + 1), [t["id"]])
        self.wait_idle(rid)
        self.assertEqual([c[0] for c in self.calls], ["codex"])
        t2 = self.st.timer(t["id"])
        self.assertEqual((t2["runs"], t2["status"]), (1, "active"))
        self.assertEqual(self.eng.fire_due_timers(time.time() + 1), [])          # ещё рано
        self.eng.fire_due_timers(t2["next_at"] + 1)
        self.wait_idle(rid)
        self.assertEqual(self.st.timer(t["id"])["status"], "done")

    def test_edit_seen_message_notifies_agents(self):
        rid = self.room["id"]
        ev = self.st.add_event(f"r:{rid}", "user", "сделай А")
        self.eng.run_chain(rid, {"lanes": [{"steps": [{"agents": ["claude"]}]}]})
        self.eng.room_edit_event(rid, ev["id"], "сделай Б")
        evs = self.st.events(f"r:{rid}")
        self.assertEqual(next(e for e in evs if e["id"] == ev["id"])["text"], "сделай Б")
        self.assertIn("исправил", evs[-1]["text"])
        self.eng.room_edit_event(rid, ev["id"], None)
        self.assertIsNone(self.st.event(ev["id"]))
        with self.assertRaises(KeyError):
            self.eng.room_edit_event("r_other", evs[-1]["id"], "x")

    def test_same_agent_in_two_lanes_is_serialized(self):
        rid = self.room["id"]
        self.eng.run_chain(rid, {"lanes": [{"steps": [{"agents": ["claude"]}]}, {"steps": [{"agents": ["claude"]}]}]})
        a, b = sorted(c[1] for c in self.calls)
        self.assertGreaterEqual(b - a, 0.14)


if __name__ == "__main__":
    unittest.main()
