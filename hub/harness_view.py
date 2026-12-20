"""Окно сессии на ПК: живая лента той же сессии, что открыта на телефоне.

python harness_view.py --session s_xxx   |   --room r_xxx
Ввод строки отправляет сообщение в ту же сессию. Команды: /native, /stop, /help, /quit.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"


def enable_vt() -> None:
    """Включает ANSI-цвета в консоли Windows без запуска shell."""
    if os.name != "nt":
        return
    import ctypes
    k = ctypes.windll.kernel32
    h = k.GetStdHandle(-11)
    mode = ctypes.c_uint32()
    if k.GetConsoleMode(h, ctypes.byref(mode)):
        k.SetConsoleMode(h, mode.value | 0x0004)


def set_title(text: str) -> None:
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(text)


enable_vt()
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
except AttributeError:
    pass

C = {"user": "\033[96m", "assistant": "\033[97m", "tool": "\033[90m", "thinking": "\033[90m", "error": "\033[91m",
     "system": "\033[33m", "note": "\033[35m", "dim": "\033[90m", "fox": "\033[38;5;208m", "end": "\033[0m"}


class View:
    def __init__(self, port: int, session: str | None, room: str | None):
        cfg = json.loads((DATA / "config.json").read_text("utf-8"))
        self.base = f"http://127.0.0.1:{port or cfg['port']}"
        self.token = cfg["token"]
        self.session, self.room = session, room
        self.scope = f"s:{session}" if session else f"r:{room}"
        self.shown: dict[int, int] = {}  # id события -> сколько символов уже напечатано
        self.lock = threading.Lock()

    def req(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method,
                                   headers={"X-Harness-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def header(self, info: dict):
        if self.session:
            s = info["session"]
            title = f"{s['adapter']} · {s.get('title') or s['id']}"
        else:
            r = info["room"]
            title = f"комната «{r['title']}» · {', '.join(r['agents'])} · {r['mode']}"
        set_title(f"BlackFox Multi-Harness — {title[:70]}")
        print(f"{C['fox']}▲ BlackFox Multi-Harness{C['end']}  {title}")
        print(f"{C['dim']}Пишите сюда — сообщение уйдёт в ту же сессию, что и на телефоне. /help — команды.{C['end']}\n")

    def show(self, ev: dict):
        with self.lock:
            role = ev["role"]
            text = ev["text"] or ""
            done = self.shown.get(ev["id"])
            if done is not None:  # дописывание потокового ответа
                if len(text) > done:
                    sys.stdout.write(C["assistant"] + text[done:] + C["end"])
                    sys.stdout.flush()
                    self.shown[ev["id"]] = len(text)
                return
            self.shown[ev["id"]] = len(text)
            who = ev.get("agent") or role
            if role == "user":
                print(f"\n{C['user']}● {who if who != 'user' else 'вы'}:{C['end']} {text}")
            elif role == "assistant":
                sys.stdout.write(f"\n{C['fox']}◆ {who}:{C['end']} {C['assistant']}{text}{C['end']}")
                sys.stdout.flush()
                if not ev.get("meta", {}).get("streaming"):
                    print()
            elif role == "tool":
                tool = ev.get("meta", {}).get("tool", "инструмент")
                print(f"\n{C['tool']}  ⚙ {tool} {text[:160]}{C['end']}")
            elif role == "thinking":
                print(f"\n{C['thinking']}  … {text[:200]}{C['end']}")
            elif role == "note":
                print(f"\n{C['note']}✎ {who}: {text}{C['end']}")
            elif role == "error":
                print(f"\n{C['error']}✖ {text}{C['end']}")
            else:
                print(f"\n{C['system']}  {text}{C['end']}")

    def follow(self):
        while True:
            try:
                r = urllib.request.Request(f"{self.base}/api/stream?scopes={self.scope}",
                                           headers={"X-Harness-Token": self.token})
                with urllib.request.urlopen(r, timeout=60) as resp:
                    for raw in resp:
                        line = raw.decode("utf-8").strip()
                        if line.startswith("data: "):
                            msg = json.loads(line[6:])
                            if msg.get("type") == "event":
                                self.show(msg["event"])
            except Exception:  # noqa: BLE001 — переподключаемся молча
                time.sleep(2)

    def run(self):
        path = f"/api/sessions/{self.session}" if self.session else f"/api/rooms/{self.room}"
        info = self.req("GET", path)
        self.header(info)
        for ev in info["events"]:
            self.show(ev)
        threading.Thread(target=self.follow, daemon=True).start()
        while True:
            try:
                line = input()
            except (EOFError, KeyboardInterrupt):
                return
            line = line.strip()
            if not line:
                continue
            try:
                if line in ("/quit", "/exit"):
                    return
                if line == "/help":
                    print(f"{C['dim']}/native — открыть эту сессию в родном CLI (окно ленты закроется)\n"
                          f"/stop — остановить текущий ход\n/quit — закрыть окно (сессия останется){C['end']}")
                elif line == "/stop":
                    self.req("POST", path + "/stop", {})
                elif line == "/native" and self.session:
                    self.req("POST", path + "/open", {"how": "native"})
                    return
                else:
                    self.req("POST", path + "/send", {"text": line, "author": "pc"} if self.session else {"text": line})
            except Exception as e:  # noqa: BLE001
                print(f"{C['error']}✖ {e}{C['end']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session")
    ap.add_argument("--room")
    ap.add_argument("--port", type=int, default=0)
    a = ap.parse_args()
    View(a.port, a.session, a.room).run()


if __name__ == "__main__":
    main()
