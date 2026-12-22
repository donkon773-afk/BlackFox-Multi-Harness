"""Программы BlackFox на этом ПК: что запущено и запуск по манифесту.

Манифесты (`blackfox.app.v1`) общие с BlackFox Link: %APPDATA%\\BlackFox\\ecosystem\\apps\\<id>.json.
Правила те же, что в крейте bf-apps; обе стороны сверяются по tests/fixtures/app-v1.json.
Наружу принимается только id: путь и аргументы программы берутся из манифеста владельца.
Остановки и перезапуска здесь нет. Только стандартная библиотека.
"""
from __future__ import annotations

import ctypes
import http.client
import json
import os
import re
import secrets
import socket
import struct
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path

SCHEMA = "blackfox.app.v1"
ORDER = ("link", "bfcode", "bfcloud", "strata", "hub", "harness", "onepc", "war-architect")
MAX_FILE = 64 * 1024


# ------------------------------------------------------------------ манифест
class BadManifest(ValueError):
    """code — короткая причина, одинаковая здесь и в bf-apps."""

    def __init__(self, code: str):
        super().__init__(PROBLEMS[code])
        self.code = code


PROBLEMS = {
    "format": "не тот тип или значение поля",
    "schema": f"неизвестная версия формата, нужна {SCHEMA}",
    "id": "id: латинские буквы, цифры и дефис",
    "title": "нет названия программы",
    "exe": "exe: нужен полный путь к файлу .exe на диске этого ПК",
    "cwd": "cwd: нужен полный путь к папке",
    "process": "process: нужно имя файла .exe без пути",
    "ports": "ports: нужны номера портов от 1 до 65535",
    "health": "health: проверка по HTTP — только адрес этого ПК (127.0.0.1)",
    "color": "color: цвет в виде #rrggbb",
    "glyph": "glyph: не больше двух символов",
    "mcp": "mcp: нужно имя и одно из двух — command или url",
    "secret": "в манифесте похоже на ключ или токен: уберите его оттуда",
    "name": "имя файла должно совпадать с id",
    "read": "файл не читается",
}
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
LOCAL_URL_RE = re.compile(r"http://(127\.0\.0\.1|localhost|\[::1\])(?::([0-9]+))?(/[!-~]*)?")
SECRET_WORDS = ("token=", "secret=", "password=", "api_key=", "api-key=", "apikey=", "bearer ")
RANDOM_RE = re.compile(r"[A-Za-z0-9_-]{20,}")


def _is_exe(s: str) -> bool:
    return len(s) > 4 and s.lower().endswith(".exe")


def _is_absolute(s: str) -> bool:
    # сетевые папки не годятся: файл там может подменить другой ПК
    return bool(re.match(r"[A-Za-z]:[\\/].", s, re.S)) and ".." not in re.split(r"[\\/]", s)


def local_url(url: str) -> tuple[str, int, str] | None:
    m = LOCAL_URL_RE.fullmatch(url)
    port = int(m[2] or 80) if m else 0
    if not 0 < port < 65536:
        return None
    return ("::1" if m[1] == "[::1]" else "127.0.0.1"), port, m[3] or "/"


def _base(path: str) -> str:
    return re.split(r"[\\/]", path)[-1]


def _no_constant(name: str):
    raise ValueError(name)  # NaN и Infinity — не JSON


def _field(obj: dict, key: str, kind, default):
    """Значение поля нужного типа; bool — не число, хотя для Python это одно и то же."""
    v = obj.get(key, default)
    if not isinstance(v, kind) or (kind is int and isinstance(v, bool)):
        raise BadManifest("format")
    return v


def _strings(obj: dict, key: str) -> list[str]:
    v = _field(obj, key, list, [])
    if not all(isinstance(x, str) for x in v):
        raise BadManifest("format")
    return list(v)


def _choice(obj: dict, key: str, allowed: tuple, default: str | None) -> str:
    v = obj.get(key, default)
    if not isinstance(v, str) or v not in allowed:
        raise BadManifest("format")
    return v


def parse(text: str) -> dict:
    """Проверенный манифест со всеми полями или BadManifest."""
    try:
        raw = json.loads(text.lstrip("\ufeff"), parse_constant=_no_constant)
        json.dumps(raw, ensure_ascii=False).encode("utf-8")  # половинки суррогатных пар
    except (ValueError, RecursionError):
        raise BadManifest("format") from None
    if not isinstance(raw, dict):
        raise BadManifest("format")
    # сначала версия: у следующей версии поля могут быть другого типа
    if raw.get("schema") != SCHEMA:
        raise BadManifest("schema")
    m = {k: _field(raw, k, str, None) for k in ("id", "title")}
    m |= {k: _field(raw, k, str, "") for k in ("about", "color", "glyph", "exe", "cwd", "process")}
    m["args"] = _strings(raw, "args")
    m["ports"] = list(_field(raw, "ports", list, []))
    if not all(type(p) is int and 0 <= p < 65536 for p in m["ports"]):
        raise BadManifest("format")
    health = _field(raw, "health", dict, {"kind": "process"})
    m["health"] = {"kind": _choice(health, "kind", ("process", "tcp", "http", "onepc_dpapi"), None),
                   "url": _field(health, "url", str, "")}
    m["open"] = {"exe": _field(_field(raw, "open", dict, {}), "exe", bool, True)}
    rule = _field(raw, "launch", dict, {})
    m["launch"] = {"policy": _choice(rule, "policy", ("user", "confirm", "never"), "confirm"),
                   "agent": _field(rule, "agent", bool, False)}
    m["protected"] = _field(raw, "protected", bool, False)
    mcp = raw.get("mcp")
    if mcp is not None:
        if not isinstance(mcp, dict):
            raise BadManifest("format")
        mcp = {"name": _field(mcp, "name", str, None), "command": _field(mcp, "command", str, ""),
               "args": _strings(mcp, "args"), "url": _field(mcp, "url", str, "")}
    m["mcp"] = mcp
    _check(m)
    m["process"] = m["process"] or _base(m["exe"])
    return m


def _check(m: dict) -> None:
    def ensure(ok, code):
        if not ok:
            raise BadManifest(code)

    # нулевой символ оборвал бы путь или командную строку на полуслове
    ensure(not any("\0" in s for s in (*m["args"], m["exe"], m["cwd"], m["process"])), "format")
    ensure(ID_RE.fullmatch(m["id"]), "id")
    ensure(m["title"].strip() and len(m["title"]) <= 60, "title")
    ensure(_is_absolute(m["exe"]) and _is_exe(m["exe"]) if m["exe"] else m["launch"]["policy"] == "never", "exe")
    ensure(not m["cwd"] or _is_absolute(m["cwd"]), "cwd")
    ensure(not re.search(r"[\\/:]", m["process"]) and _is_exe(m["process"]) if m["process"] else m["exe"], "process")
    kind = m["health"]["kind"]
    ensure(0 not in m["ports"] and len(m["ports"]) <= 16 and (m["ports"] or kind not in ("tcp", "http")), "ports")
    ensure(kind != "http" or local_url(m["health"]["url"]), "health")
    ensure(not m["color"] or re.fullmatch(r"#[0-9a-fA-F]{6}", m["color"]), "color")
    ensure(len(m["glyph"]) <= 2, "glyph")
    texts = [*m["args"], m["health"]["url"]]
    if m["mcp"]:
        name, url = m["mcp"]["name"], m["mcp"]["url"]
        ensure(ID_RE.fullmatch(name.replace("_", "-")) and bool(m["mcp"]["command"]) != bool(url)
               and (not url or url.startswith(("http://", "https://"))), "mcp")
        texts += [url, *m["mcp"]["args"]]
        # у этого хаба токен записывают прямо в путь
        ensure(not any(RANDOM_RE.fullmatch(part) for part in url.split("/")[3:]), "secret")
    ensure(not any(w in t.lower() for t in texts for w in SECRET_WORDS), "secret")


def apps_dir() -> Path:
    root = os.environ.get("BLACKFOX_ECOSYSTEM")
    return (Path(root) if root else Path(os.environ.get("APPDATA", "")) / "BlackFox" / "ecosystem") / "apps"


def load_dir(folder: Path) -> tuple[list[dict], list[dict]]:
    """(программы, файлы с ошибками): сломанный манифест не прячет остальные."""
    apps, bad = [], []
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            try:
                if f.stat().st_size > MAX_FILE:
                    raise BadManifest("read")
                text = f.read_bytes().decode("utf-8")
            except (OSError, UnicodeDecodeError):
                raise BadManifest("read") from None
            m = parse(text)
            if f.stem.lower() != m["id"]:
                raise BadManifest("name")
            apps.append(m)
        except BadManifest as e:
            bad.append({"file": f.name, "code": e.code, "error": str(e)})
    apps.sort(key=lambda m: (ORDER.index(m["id"]) if m["id"] in ORDER else len(ORDER), m["id"]))
    return apps, bad


# ------------------------------------------------------------------ наблюдения (WinAPI)
if os.name == "nt":
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ip = ctypes.WinDLL("iphlpapi")
    _H, _DW = wintypes.HANDLE, wintypes.DWORD
    _k32.CreateToolhelp32Snapshot.argtypes, _k32.CreateToolhelp32Snapshot.restype = [_DW, _DW], _H
    _k32.OpenProcess.argtypes, _k32.OpenProcess.restype = [_DW, wintypes.BOOL, _DW], _H
    _k32.CloseHandle.argtypes = [_H]
    _k32.QueryFullProcessImageNameW.argtypes = [_H, _DW, wintypes.LPWSTR, ctypes.POINTER(_DW)]
    _k32.ProcessIdToSessionId.argtypes = [_DW, ctypes.POINTER(_DW)]
    _k32.GetCurrentProcess.restype = _H
    _k32.IsProcessInJob.argtypes = [_H, _H, ctypes.POINTER(wintypes.BOOL)]
    _ip.GetExtendedTcpTable.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DW), wintypes.BOOL, wintypes.ULONG,
                                        ctypes.c_int, wintypes.ULONG]

    class _Entry(ctypes.Structure):
        _fields_ = [("dwSize", _DW), ("cntUsage", _DW), ("th32ProcessID", _DW),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", _DW), ("cntThreads", _DW),
                    ("th32ParentProcessID", _DW), ("pcPriClassBase", wintypes.LONG), ("dwFlags", _DW),
                    ("szExeFile", wintypes.WCHAR * 260)]

    _k32.Process32FirstW.argtypes = _k32.Process32NextW.argtypes = [_H, ctypes.POINTER(_Entry)]


def _session(pid: int) -> int:
    s = _DW()
    _k32.ProcessIdToSessionId(pid, ctypes.byref(s))
    return s.value


def _path(pid: int) -> str | None:
    """Файл процесса; None — запущен с правами администратора, путь закрыт."""
    h = _k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf, n = ctypes.create_unicode_buffer(32768), _DW(32768)
        return buf.value if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else None
    finally:
        _k32.CloseHandle(h)


def _processes() -> list[dict]:
    snap = _k32.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    if snap in (None, ctypes.c_void_p(-1).value):
        return []
    out, e = [], _Entry()
    e.dwSize = ctypes.sizeof(e)
    try:
        ok = _k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append({"pid": e.th32ProcessID, "ppid": e.th32ParentProcessID, "name": e.szExeFile,
                        "path": None, "session": 0})
            ok = _k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        _k32.CloseHandle(snap)
    return out


def _listeners() -> list[tuple[int, int]]:
    """(порт, PID) всех слушающих TCP-сокетов, IPv4 и IPv6."""
    out = []
    # строка таблицы: (размер, место порта, место PID); порт — в сетевом порядке байтов
    for family, (row, port_at, pid_at) in ((socket.AF_INET, (24, 8, 20)), (socket.AF_INET6, (56, 20, 52))):
        size, buf = _DW(0), None
        for _ in range(5):  # таблица может вырасти между вызовами
            rc = _ip.GetExtendedTcpTable(buf, ctypes.byref(size), False, int(family), 3, 0)
            if rc == 0 and buf is not None:
                data = buf.raw
                for i in range(struct.unpack_from("<I", data)[0]):
                    at = 4 + i * row
                    out.append((struct.unpack_from(">H", data, at + port_at)[0],
                                struct.unpack_from("<I", data, at + pid_at)[0]))
                break
            if rc not in (0, 122):  # ERROR_INSUFFICIENT_BUFFER
                break
            size.value += 4096
            buf = ctypes.create_string_buffer(size.value)
    return out


def _norm(path: str) -> str:
    return path.replace("/", "\\").removeprefix("\\\\?\\").lower()


def take_snapshot(apps: list[dict]) -> dict:
    """Один снимок на все программы: пути нужны только у процессов с их именами."""
    procs = _processes()
    for p in procs:
        same = [m for m in apps if m["process"].lower() == p["name"].lower()]
        if not same:
            continue
        p["path"], p["session"] = _path(p["pid"]), _session(p["pid"])
        for m in same if p["path"] else ():
            try:  # одну папку можно назвать по-разному (subst, ссылка)
                if m["exe"] and os.path.samefile(p["path"], m["exe"]):
                    p["path"] = m["exe"]
                    break
            except OSError:
                pass
    return {"session": _session(os.getpid()), "processes": procs, "listeners": _listeners()}


def _port_of(m: dict, seen: dict, pid: int) -> int | None:
    parents = {p["pid"]: p["ppid"] for p in seen["processes"]}

    def ours(at: int) -> bool:
        # PID переиспользуются, и цепочка родителей может замкнуться: дальше восьми не идём
        for _ in range(8):
            if at == pid:
                return True
            if at not in parents:
                return False
            at = parents[at]
        return False

    return next((port for port in m["ports"] if any(p == port and ours(o) for p, o in seen["listeners"])), None)


def classify(m: dict, seen: dict, exe_exists: bool) -> dict:
    """Состояние по снимку: running, stopped, foreign (порт занят чужим или другая копия), missing."""
    def found(state, p, port=None):
        return {"state": state, "pid": p["pid"], "port": port, "name": p["name"]}

    def named(p):
        return p["name"].lower() == m["process"].lower()

    def ours(p):
        return p["path"] is None or not m["exe"] or _norm(p["path"]) == _norm(m["exe"])

    kind = m["health"]["kind"]
    # Имя процесса указывает на программу, только если это её собственный файл: под именем
    # pythonw.exe работают десятки разных сценариев, их различает порт.
    by_name = kind in ("process", "onepc_dpapi") or (
        m["exe"] and not m["args"] and _base(m["exe"]).lower() == m["process"].lower())
    foreign = None
    if by_name:
        all_named = sorted((p for p in seen["processes"] if named(p) and p["session"] == seen["session"]),
                           key=lambda p: p["pid"])
        mine = [p for p in all_named if ours(p)]
        other = next((p for p in all_named if not ours(p)), None)
        foreign = other and found("foreign", other)
        if mine:
            pids = {p["pid"] for p in mine}
            # главный — тот, кого запустил не такой же процесс
            main = next((p for p in mine if p["ppid"] not in pids), mine[0])
            return found("running", main, _port_of(m, seen, main["pid"]))
    if kind != "process":
        by_pid = {p["pid"]: p for p in seen["processes"]}
        for port in m["ports"]:
            for p in (by_pid.get(o) for q, o in seen["listeners"] if q == port):
                if p is None:
                    continue
                if named(p) and ours(p):
                    return found("running", p, port)
                foreign = foreign or found("foreign", p, port)
    return foreign or {"state": "stopped" if not m["exe"] or exe_exists else "missing",
                       "pid": None, "port": None, "name": ""}


def _http_ok(url: str) -> bool:
    """Отвечает ли адрес этого ПК кодом 2xx. Без переадресаций: манифест не водит хаб по сети."""
    host, port, path = local_url(url)
    con = http.client.HTTPConnection(host, port, timeout=0.7)
    try:
        con.request("GET", path)
        return 200 <= con.getresponse().status < 300
    except (OSError, http.client.HTTPException):
        return False
    finally:
        con.close()


def status(m: dict, seen: dict) -> dict:
    st = classify(m, seen, os.path.isfile(m["exe"]))
    st["health"] = _http_ok(m["health"]["url"]) if st["state"] == "running" and m["health"]["kind"] == "http" else None
    return st


def refusal(m: dict, st: dict) -> str | None:
    """Почему программу отсюда не открыть; None — можно (возможно, после вопроса)."""
    if m["launch"]["policy"] == "never" or not m["open"]["exe"]:
        return "never"
    if m["protected"]:
        return "protected"
    return None if st["state"] == "stopped" else st["state"]


def why(code: str, st: dict) -> str:
    if code == "foreign" and st["port"]:
        return f"порт {st['port']} занят программой {st['name']}"
    return {"never": "отсюда не запускается",
            "protected": "важная служба: её запускают и останавливают вручную",
            "running": "уже запущена",
            "foreign": "уже запущена другая копия этой программы",
            "missing": "файл программы не найден"}[code]


# ------------------------------------------------------------------ запуск
PRIVATE_WORDS = ("TOKEN", "SECRET", "PASSWORD", "PASSWD", "PASSPHRASE", "CREDENTIAL", "COOKIE", "API_KEY",
                 "APIKEY", "PRIVATE_KEY", "ACCESS_KEY")
PRIVATE_ENDS = ("_KEY", "_PAT", "_AUTH", "_PWD")
PRIVATE_STARTS = ("CLAUDE", "PYTHON", "BFLINK_", "BLACKFOX_ECOSYSTEM", "VIRTUAL_ENV")


def is_private_env(name: str, value: str) -> bool:
    """Ключи и пароли, а также переменные самого хаба (чужой Python) программе не передаём."""
    n = name.upper()
    return (any(w in n for w in PRIVATE_WORDS) or n.endswith(PRIVATE_ENDS) or n.startswith(PRIVATE_STARTS)
            or bool(re.match(r"[^/?#]*:[^/?#]*@", value.partition("://")[2])))  # http://логин:пароль@прокси


def _in_job(handle) -> bool:
    yes = wintypes.BOOL()
    return bool(_k32.IsProcessInJob(handle, None, ctypes.byref(yes)) and yes.value)


def spawn(m: dict) -> subprocess.Popen:
    """Запускает программу так, чтобы она пережила хаб: без консоли, дескрипторов и задания (job)."""
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    trapped = _in_job(_k32.GetCurrentProcess())
    if trapped:
        flags |= subprocess.CREATE_BREAKAWAY_FROM_JOB
    try:
        proc = subprocess.Popen([m["exe"], *m["args"]], cwd=m["cwd"] or os.path.dirname(m["exe"]),
                                env={k: v for k, v in os.environ.items() if not is_private_env(k, v)},
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                close_fds=True, creationflags=flags)
    except OSError as e:
        if trapped and e.winerror == 5:
            raise RuntimeError("хаб запущен внутри другой программы, и та закрыла бы новую вместе с собой: "
                               "запустите хаб через start_hub.ps1") from None
        raise RuntimeError(f"Windows не запустила программу: {e.strerror or e}") from None
    if trapped and _in_job(int(proc._handle)):  # вышли только из внутреннего задания
        proc.kill()
        raise RuntimeError("хаб запущен внутри другой программы: запустите его через start_hub.ps1")
    return proc


class NotOwner(Exception):
    """Запрос пришёл с общим токеном хаба: он есть и у каждого ИИ-агента."""

    def __init__(self, what: str = "разрешить запуск", other: str = "откройте программу в окне BlackFox Link"):
        super().__init__(f"{what} может только владелец, а здесь общий токен, который есть и у ИИ-агентов. "
                         f"Подключите телефон или панель заново (на ПК: start_hub.ps1 -Pair) или {other}")


class AppManager:
    """Список программ, запуск и просьбы ИИ-агентов, которые решает владелец."""

    def __init__(self, data_dir: Path, bus, folder: Path | None = None):
        self.file = data_dir / "apps.json"
        self.log_file = data_dir / "apps_log.jsonl"
        self.bus = bus
        self.folder = folder
        self.lock = threading.RLock()
        self.children: dict[str, subprocess.Popen] = {}  # запущенные нами: порт может открыться не сразу
        try:
            self.requests = json.loads(self.file.read_text("utf-8"))["requests"]
        except (OSError, ValueError, KeyError, TypeError):
            self.requests = []

    def _load(self) -> tuple[list[dict], list[dict]]:
        return load_dir(self.folder or apps_dir())

    def _find(self, app_id: str) -> dict:
        m = next((m for m in self._load()[0] if m["id"] == app_id), None)
        if m is None:
            raise KeyError(f"нет программы {app_id}")
        return m

    @staticmethod
    def _public(m: dict, st: dict) -> dict:
        """Без путей и аргументов: телефону и агентам они не нужны."""
        code = refusal(m, st)
        return {"id": m["id"], "title": m["title"], "about": m["about"], "color": m["color"], "glyph": m["glyph"],
                "state": st["state"], "pid": st["pid"], "port": st["port"], "process": st["name"],
                "health": st["health"], "protected": m["protected"], "policy": m["launch"]["policy"],
                "agent": m["launch"]["agent"], "can_launch": code is None, "refusal": code,
                "reason": why(code, st) if code else ""}

    def list(self) -> list[dict]:
        apps, _ = self._load()
        seen = take_snapshot(apps)
        return [self._public(m, status(m, seen)) for m in apps]

    def inbox(self) -> dict:
        """Просьбы агентов (ждущие решения и несколько последних) и манифесты с ошибками."""
        with self.lock:
            recent = self.requests[::-1]
        return {"pending": [r for r in recent if r["status"] == "pending"],
                "history": [r for r in recent if r["status"] != "pending"][:10], "bad": self._load()[1]}

    def _ready(self, m: dict) -> None:
        """Бросает RuntimeError с причиной, если открыть нельзя."""
        st = status(m, take_snapshot([m]))
        code = refusal(m, st)
        child = self.children.get(m["id"])
        if code is None and child is not None and child.poll() is None:
            code = "running"
        if code:
            raise RuntimeError(f"{m['title']}: {why(code, st)}")

    def _start(self, m: dict, by: str) -> dict:
        with self.lock:  # два нажатия подряд не должны открыть программу дважды
            try:
                self._ready(m)
                proc = self.children[m["id"]] = spawn(m)
            except RuntimeError as e:
                self._log(m["id"], by, "failed", str(e))
                raise
        self._log(m["id"], by, "started", "")
        self.bus.publish("apps", {"type": "app_started", "id": m["id"], "by": by})
        return {"id": m["id"], "pid": proc.pid, "status": "started"}

    def launch(self, app_id: str, confirmed: bool = False, *, owner: bool) -> dict:
        """Нажали «Открыть» в приложении. Без ключа владельца (owner) — только то, что манифест
        разрешает и агентам: иначе агент открыл бы программу сам, в обход своей просьбы."""
        m = self._find(app_id)
        if not owner and not m["launch"]["agent"]:
            raise NotOwner
        if m["launch"]["policy"] == "confirm" and not confirmed:
            self._ready(m)  # сначала причина отказа, вопрос — только если запуск возможен
            raise ValueError(f"{m['title']}: нужно подтверждение")
        return self._start(m, "user" if owner else "shared-token")

    def submit(self, app_id: str, by: str, reason: str = "") -> dict:
        """Просьба ИИ-агента. Сразу выполняется, только если владелец разрешил это в манифесте."""
        m = self._find(app_id)
        if m["launch"]["agent"]:
            return self._start(m, by)
        self._ready(m)
        with self.lock:
            old = next((r for r in self.requests
                        if r["status"] == "pending" and r["app"] == app_id and r["by"] == by), None)
            if old:
                return old
            req = {"id": secrets.token_hex(4), "app": app_id, "title": m["title"], "by": by,
                   "reason": str(reason or "")[:600], "created": int(time.time()), "status": "pending"}
            self.requests = [*self.requests, req][-200:]
            self._save()
        self.bus.publish("apps", {"type": "app_request", "request": req})
        return req

    def decide(self, rid: str, approve: bool, *, owner: bool) -> dict:
        """Ответ на просьбу агента. Отклонить может любой, разрешить — только владелец."""
        if approve and not owner:
            raise NotOwner
        with self.lock:
            req = next((r for r in self.requests if r["id"] == rid), None)
            if req is None:
                raise KeyError(f"нет просьбы {rid}")
            if req["status"] != "pending":
                raise ValueError(f"просьба уже решена: {req['status']}")
            req["decided"] = int(time.time())
            if approve:
                try:
                    self._start(self._find(req["app"]), req["by"])
                    req["status"] = "done"
                except (RuntimeError, KeyError) as e:
                    req["status"], req["error"] = "failed", str(e).strip("'")[:300]
            else:
                req["status"] = "rejected"
                self._log(req["app"], req["by"], "rejected", "")
            self._save()
        self.bus.publish("apps", {"type": "app_request", "request": req})
        return req

    def asked_by(self, client: str) -> list[dict]:
        with self.lock:
            return [r for r in self.requests if r["by"] == client][-10:][::-1]

    def _save(self) -> None:
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"requests": self.requests}, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(self.file)

    def _log(self, app_id: str, by: str, result: str, error: str) -> None:
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "app": app_id, "by": by, "result": result, "error": error}
        with self.log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
