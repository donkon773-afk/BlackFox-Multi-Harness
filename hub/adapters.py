"""Адаптеры CLI-клиентов: загрузка манифестов, сборка команд, разбор потокового вывода.

Каждый клиент описан JSON-манифестом в hub/adapters/*.json. Код здесь общий: чтобы
подключить новый CLI, достаточно положить манифест (см. README, раздел «Новый клиент»).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

ADAPTER_DIR = Path(__file__).resolve().parent / "adapters"
USER_ADAPTER_DIR = Path(__file__).resolve().parent / "data" / "adapters"

# Переменные, по которым вложенные CLI решают, что их запустили «изнутри» другой сессии.
STRIP_ENV = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")


# ---------------------------------------------------------------- пути в JSON

_TOKEN = re.compile(r"([^.\[\]]+)|\[(\*|-?\d+|[^\]=]+=[^\]]*)\]")


def _walk(obj: Any, path: str) -> list[Any]:
    """Мини-язык путей: a.b[0].c, a[*].b, a[type=text].text. Возвращает все совпадения."""
    cur = [obj]
    for name, idx in _TOKEN.findall(path):
        nxt: list[Any] = []
        for item in cur:
            if name:
                if isinstance(item, dict) and name in item:
                    nxt.append(item[name])
            elif idx == "*":
                if isinstance(item, list):
                    nxt.extend(item)
            elif "=" in idx:
                key, val = idx.split("=", 1)
                if isinstance(item, list):
                    nxt.extend(x for x in item if isinstance(x, dict) and str(x.get(key)) == val)
            else:
                if isinstance(item, list):
                    try:
                        nxt.append(item[int(idx)])
                    except IndexError:
                        pass
        cur = nxt
    return cur


def get_text(obj: Any, path: str | None) -> str:
    if not path:
        return ""
    parts = []
    for v in _walk(obj, path):
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, (int, float)):
            parts.append(str(v))
        elif v is not None:
            parts.append(json.dumps(v, ensure_ascii=False))
    return "".join(parts) if len(parts) <= 1 else "\n".join(p for p in parts if p)


def _matches(obj: Any, cond: dict) -> bool:
    for key, want in cond.items():
        got = _walk(obj, key)
        if want == "*":
            if not got:
                return False
        elif isinstance(want, str) and want.startswith("!"):
            banned = {w.lower() for w in want[1:].split("|")}
            if any(str(g).lower() in banned for g in got):
                return False
        elif not any(str(g).lower() == str(want).lower() for g in got):
            return False
    return True


# ---------------------------------------------------------------- адаптер

class Adapter:
    def __init__(self, manifest: dict, source: Path):
        self.m = manifest
        self.source = source
        self.id: str = manifest["id"]
        self.name: str = manifest.get("name", self.id)
        self._bin: str | None = None

    # --- сведения
    @property
    def enabled(self) -> bool:
        return bool(self.m.get("enabled", True))

    @property
    def cloud(self) -> bool:
        return self.m.get("kind") == "managed_agent"

    def binary(self) -> str | None:
        if self.cloud:  # облачный агент: «установлен», когда есть SDK и задан агент
            import cloud_agent
            return "Claude Platform" if cloud_agent.ready() else None
        if self._bin is None:
            for cand in self.m.get("bin", [self.id]):
                cand = os.path.expandvars(os.path.expanduser(cand))
                found = shutil.which(cand)
                if found:
                    self._bin = found
                    break
            else:
                self._bin = ""
        return self._bin or None

    def launcher(self) -> list[str]:
        """Префикс команды. npm-обёртку .cmd разворачиваем в node + js, чтобы обойти cmd.exe."""
        b = self.binary()
        if not b:
            return []
        if b.lower().endswith(".cmd"):
            try:
                txt = Path(b).read_text("utf-8", "replace")
                m = re.search(r'"%dp0%\\([^"]+?\.(?:js|mjs|cjs))"', txt, re.I)
                node = shutil.which("node")
                if m and node:
                    js = Path(b).parent / m.group(1)
                    if js.exists():
                        return [node, str(js)]
            except OSError:
                pass
        return [b]

    def options_with_suggestions(self) -> dict:
        opts = json.loads(json.dumps(self.m.get("options", {})))
        for spec in opts.values():
            src = spec.pop("suggest_file", None)
            if not src:
                continue
            try:
                f = Path(os.path.expanduser(src["file"]))
                found = [str(v) for v in _walk(json.loads(f.read_text("utf-8")), src["path"]) if v]
                spec["suggest"] = list(dict.fromkeys(found + spec.get("suggest", [])))
            except (OSError, ValueError):
                pass
        return opts

    def public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "vendor": self.m.get("vendor", ""),
            "color": self.m.get("color", "#888"),
            "glyph": self.m.get("glyph", self.name[:1]),
            "enabled": self.enabled,
            "installed": bool(self.binary()),
            "binary": self.binary() or "",
            "note": self.m.get("note", ""),
            "options": self.options_with_suggestions(),
            "autonomy": bool(self.m.get("autonomy")),
            "features": self.m.get("features", []),
            "has_mcp": bool(self.m.get("mcp")),
            "memory_file": self.m.get("memory_file", ""),
            "native": bool(self.m.get("native")),
            "cloud": self.cloud,
        }

    # --- сборка аргументов
    def with_autonomy(self, options: dict | None, level: str, explicit: bool) -> dict:
        """Подставляет режим разрешений по уровню авторазрешения (auto | full).

        Уровень «off» ничего не меняет. Режимы из keep («только план», «только чтение»)
        общий переключатель не отменяет: для этого уровень надо задать в самой сессии.
        """
        out = dict(options or {})
        spec = self.m.get("autonomy")
        if not spec or level not in ("auto", "full"):
            return out
        key = spec["option"]
        if not explicit and out.get(key) in spec.get("keep", []):
            return out
        out[key] = spec[level]
        return out

    def option_args(self, options: dict | None) -> list[str]:
        out: list[str] = []
        for key, spec in self.m.get("options", {}).items():
            val = (options or {}).get(key, spec.get("default", ""))
            if val in (None, "", False):
                continue
            typ = spec.get("type", "text")
            if typ == "choice":
                for ch in spec.get("choices", []):
                    if str(ch.get("value")) == str(val):
                        out += [a.replace("{value}", str(val)) for a in ch.get("args", [])]
                        break
            elif typ == "bool":
                if val in (True, "true", "1", 1, "on"):
                    out += list(spec.get("args", []))
            elif typ == "args":
                out += split_args(str(val))
            else:
                out += [a.replace("{value}", str(val)) for a in spec.get("args", ["{value}"])]
        return out

    def build_turn(self, *, prompt: str, native_id: str | None, options: dict | None,
                   cwd: str, prompt_file: str) -> tuple[list[str], bytes | None]:
        """Команда одного хода: новая сессия или продолжение по native_id."""
        bin_path = self.binary()
        if not bin_path:
            raise RuntimeError(f"{self.name}: исполняемый файл не найден ({', '.join(self.m.get('bin', []))})")
        tpl = self.m["turn"]["resume" if native_id else "new"]
        via = self.m["turn"].get("prompt_via", "stdin")
        opts = self.option_args(options)
        argv: list[str] = self.launcher()
        head = len(argv)
        for a in tpl:
            if a == "{opts}":
                argv += opts
                continue
            a = (a.replace("{native_id}", native_id or "")
                  .replace("{cwd}", cwd)
                  .replace("{prompt_file}", prompt_file))
            if "{prompt}" in a:
                a = a.replace("{prompt}", prompt)
            argv.append(a)
        if "{opts}" not in tpl:
            argv[head:head] = opts
        stdin = prompt.encode("utf-8") if via == "stdin" else None
        return argv, stdin

    def native_command(self, native_id: str | None, cwd: str) -> list[str] | None:
        nat = self.m.get("native")
        if not nat or not self.binary():
            return None
        tpl = nat["resume"] if native_id else nat["new"]
        return self.launcher() + [a.replace("{native_id}", native_id or "").replace("{cwd}", cwd) for a in tpl]

    def mcp_command(self, action: str, name: str, url: str, token: str = "") -> list[str] | None:
        spec = (self.m.get("mcp") or {}).get(action)
        if not spec or not self.binary():
            return None
        return self.launcher() + [a.replace("{name}", name).replace("{url}", url).replace("{token}", token) for a in spec]

    # --- разбор вывода
    def parser(self) -> "StreamParser":
        return StreamParser(self.m.get("parser", {"format": "text"}))


def split_args(s: str) -> list[str]:
    import shlex
    try:
        return shlex.split(s, posix=True)
    except ValueError:
        return s.split()


class StreamParser:
    """Переводит строки stdout клиента в единые события хаба.

    События: {"kind": "session", "id"} | {"kind": "text", "text", "delta"} |
             {"kind": "tool", "name", "text"} | {"kind": "thinking", "text"} |
             {"kind": "final", "text"} | {"kind": "error", "text"} | {"kind": "usage", "data"}
    """

    def __init__(self, spec: dict):
        self.spec = spec
        self.fmt = spec.get("format", "text")
        self.rules = spec.get("rules", [])

    def feed(self, line: str) -> list[dict]:
        line = line.rstrip("\r\n")
        if not line.strip():
            return []
        if self.fmt == "text":
            return [{"kind": "text", "text": line + "\n", "delta": True}]
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            # Не-JSON строки (предупреждения) показываем как служебные, но не как ответ.
            return [{"kind": "log", "text": line}]
        out: list[dict] = []
        for rule in self.rules:
            if not _matches(obj, rule.get("match", {})):
                continue
            if "session_id" in rule:
                sid = get_text(obj, rule["session_id"])
                if sid:
                    out.append({"kind": "session", "id": sid})
            if "text" in rule:
                t = get_text(obj, rule["text"])
                if t:
                    out.append({"kind": "text", "text": t, "delta": bool(rule.get("delta"))})
            if "thinking" in rule:
                t = get_text(obj, rule["thinking"])
                if t:
                    out.append({"kind": "thinking", "text": t})
            if "tool" in rule:
                names = [str(v) for v in _walk(obj, rule["tool"]) if v]
                detail = get_text(obj, rule.get("tool_input")) if rule.get("tool_input") else ""
                for n in names:
                    out.append({"kind": "tool", "name": n, "text": detail[:600]})
            if "final" in rule:
                out.append({"kind": "final", "text": get_text(obj, rule["final"])})
            if "denied" in rule:
                names = [str(v) for v in _walk(obj, rule["denied"]) if v]
                if names:
                    out.append({"kind": "denied", "tools": list(dict.fromkeys(names))})
            if "error" in rule:
                t = get_text(obj, rule["error"]) or "ошибка"
                out.append({"kind": "error", "text": t})
            if "usage" in rule:
                u = _walk(obj, rule["usage"])
                if u:
                    out.append({"kind": "usage", "data": u[0]})
            if rule.get("stop", True):
                break
        return out


# ---------------------------------------------------------------- реестр

class Registry:
    def __init__(self):
        self.adapters: dict[str, Adapter] = {}
        self.reload()

    def reload(self) -> None:
        found: dict[str, Adapter] = {}
        for folder in (ADAPTER_DIR, USER_ADAPTER_DIR):
            if not folder.is_dir():
                continue
            for f in sorted(folder.glob("*.json")):
                try:
                    m = json.loads(f.read_text("utf-8"))
                    found[m["id"]] = Adapter(m, f)  # пользовательский манифест перекрывает встроенный
                except Exception as e:  # noqa: BLE001 — битый манифест не должен ронять хаб
                    print(f"[adapters] пропущен {f.name}: {e}")
        self.adapters = found

    def get(self, aid: str) -> Adapter:
        a = self.adapters.get(aid)
        if not a:
            raise KeyError(f"нет адаптера «{aid}»")
        return a

    def all(self) -> list[Adapter]:
        return list(self.adapters.values())


def clean_env(extra: dict | None = None) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in STRIP_ENV}
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env["NO_COLOR"] = "1"
    env["FORCE_COLOR"] = "0"
    if extra:
        env.update(extra)
    return env


def run_quick(argv: list[str], timeout: int = 60, cwd: str | None = None) -> tuple[int, str]:
    """Короткая служебная команда (mcp add/list, --version)."""
    try:
        p = subprocess.run(argv, capture_output=True, timeout=timeout, cwd=cwd, env=clean_env(),
                           stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        text = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")
        return p.returncode, text.strip()
    except subprocess.TimeoutExpired:
        return -1, "таймаут"
    except OSError as e:
        return -1, str(e)
