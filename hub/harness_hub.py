"""BlackFox Multi-Harness — хаб на ПК.

Запуск:  python harness_hub.py [--port 5833]
Телефон (APK) и окно на ПК подключаются к нему по HTTP + SSE. Только стандартная библиотека.
"""
from __future__ import annotations

import argparse
import http.client
import ipaddress
import json
import mimetypes
import os
import queue
import re
import secrets
import socket
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from adapters import Registry  # noqa: E402
from apps import AppManager, NotOwner, apps_dir  # noqa: E402
from artifacts import detect_kind, discover_native_artifacts, make_diff, read_artifact_file  # noqa: E402
import chains  # noqa: E402
from engine import Engine  # noqa: E402
from mcp_server import McpServer  # noqa: E402
from router import RouterManager, seal, unseal  # noqa: E402
from store import Store  # noqa: E402

VERSION = "0.7.1"
HUB_DIR = Path(__file__).resolve().parent
DATA = HUB_DIR / "data"
WEB = HUB_DIR.parent / "web"
ALLOWED_NETS = [ipaddress.ip_network(n) for n in
                ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "::1/128")]


def read_config() -> dict:
    f = DATA / "config.json"
    for wait in (0.1, 0.2, 0.4, None):
        try:
            return json.loads(f.read_text("utf-8")) if f.exists() else {}
        except (ValueError, PermissionError):  # работающий хаб как раз записывает файл
            if wait is None:
                raise
            time.sleep(wait)


def load_config(port: int | None) -> dict:
    DATA.mkdir(parents=True, exist_ok=True)
    cfg = read_config()
    before = dict(cfg)
    cfg.setdefault("port", 5833)
    if port:
        cfg["port"] = port
    cfg.setdefault("token", secrets.token_urlsafe(24))
    cfg.setdefault("default_cwd", str(Path.home() / "Desktop") if (Path.home() / "Desktop").is_dir() else str(Path.home()))
    cfg.setdefault("workspaces", [cfg["default_cwd"]])
    cfg.setdefault("open_on_pc", True)
    cfg.setdefault("autonomy", "off")
    if cfg != before:
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    (DATA / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")


# Общий токен хаба есть у каждого ИИ-клиента: он записан в адресе MCP. Поэтому согласие владельца
# подтверждает отдельный ключ. Его получают только телефон и панель при подключении (--print-pair),
# MCP его не принимает. В config.json он лежит под DPAPI: прочитать файл хаба для согласия мало.
def owner_key(cfg: dict) -> str:
    """Ключ владельца; пусто — его ещё нет или он запечатан другой учётной записью Windows."""
    try:
        return unseal(cfg["owner_key"])
    except (KeyError, TypeError, ValueError, RuntimeError):
        return ""


def ensure_owner_key(cfg: dict) -> str:
    """Создаёт ключ при первом запуске. Делает это только сам хаб: ключ, напечатанный раньше,
    ещё работающий старый хаб не узнал бы."""
    key = owner_key(cfg)
    if key:
        return key
    key = secrets.token_urlsafe(24)
    try:
        cfg["owner_key"] = seal(key)
    except RuntimeError as e:
        print(f"  ключ владельца не создан, запуск программ с телефона недоступен: {e}", flush=True)
        return ""
    save_config(cfg)
    return key


def local_ips() -> list[str]:
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.0.1", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith("127."))


class App:
    def __init__(self, port: int | None):
        self.cfg = load_config(port)
        self.owner_key = ensure_owner_key(self.cfg)
        self.store = Store(DATA / "harness.db")
        self.reg = Registry()
        self.engine = Engine(self.store, self.reg, self.cfg)
        self.mcp = McpServer(self.store, self.engine, self.reg)
        self.router = RouterManager(DATA, self.store.bus)
        self.mcp.router = self.router
        self.apps = AppManager(DATA, self.store.bus)
        self.mcp.apps = self.apps
        self.engine.cloud.mcp = self.mcp  # облачный агент вызывает ту же шину
        self.engine.start_scheduler()     # таймеры комнат

    def pair_info(self) -> dict:
        return pair_info(self.cfg)


def pair_info(cfg: dict, key: str = "") -> dict:
    """Данные для подключения. key — ключ владельца: только для --print-pair, в ответы API он не попадает.
    token — для телефона и панели, mcp_token — для ИИ-клиентов."""
    token = key or cfg["token"]
    urls = [f"http://{ip}:{cfg['port']}" for ip in local_ips()]
    lan = next((u for u in urls if "//192.168." in u), urls[0] if urls else "")
    name = socket.gethostname()
    return {"urls": urls, "token": token, "owner": bool(key), "mcp_token": cfg["token"], "name": name,
            "deeplink": f"bfharness://pair?url={urllib.parse.quote(lan, safe=':/')}&token={token}"
                        f"&name={urllib.parse.quote(name)}"}


# ------------------------------------------------------------------ запуск рядом с работающим хабом
def running_features(port: int, wait: float = 0) -> list | None:
    """Возможности хаба, который сейчас отвечает на этом порту; None — там никого нет.
    wait — сколько секунд ждать хаб, который только запускается."""
    until = time.monotonic() + wait
    while True:
        con = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            con.request("GET", "/api/health")
            d = json.loads(con.getresponse().read())
            return list(d.get("features") or [])
        except ConnectionRefusedError:
            if time.monotonic() >= until:
                return None
            time.sleep(0.3)
        except (OSError, http.client.HTTPException, ValueError, AttributeError, TypeError):
            return []  # кто-то отвечает, но не так, как эта версия хаба
        finally:
            con.close()


def pair_config(port: int | None, wait: float = 0) -> dict:
    """Настройки для --print-pair. Файл принадлежит работающему хабу, поэтому здесь он только читается;
    создаётся он, лишь когда хаб ещё ни разу не запускали. Если хаб как раз запускается, файл создаст он:
    иначе токен в файле мог бы отличаться от того, который хаб держит в памяти."""
    until = time.monotonic() + wait
    cfg = read_config()
    while not cfg.get("token") and time.monotonic() < until:
        time.sleep(0.3)
        cfg = read_config()
    if not cfg.get("token"):
        return load_config(port)
    cfg["port"] = port or cfg.get("port", 5833)
    return cfg


def pair_key(cfg: dict, wait: float = 0) -> str:
    """Ключ владельца, если его примет хаб, который сейчас работает. Прежняя версия хаба ключа не знает,
    даже когда он уже записан в config.json: ей подходит только общий токен."""
    features = running_features(cfg["port"], wait)
    if wait:  # только что запущенный хаб мог создать ключ после того, как файл прочитали
        cfg.update({k: v for k, v in read_config().items() if k in ("token", "owner_key")})
    return owner_key(cfg) if features is None or "owner-key" in features else ""


def router_url(cfg: dict, wait: float = 0) -> str:
    """Адрес окна «Роутер»; пусто — хаб не запущен. Ключа в адресе нет: он виден в списке процессов и остаётся
    в журнале браузера. Вместо ключа — билет на один вход; прежняя версия хаба билетов не выдаёт, ей нужен
    общий токен."""
    if running_features(cfg["port"], wait) is None:
        return ""
    key = pair_key(cfg)
    page = f"http://127.0.0.1:{cfg['port']}/router.html"
    if key:
        con = http.client.HTTPConnection("127.0.0.1", cfg["port"], timeout=10)
        try:
            con.request("POST", "/api/ticket", headers={"X-Harness-Token": key})
            r = con.getresponse()
            d = json.loads(r.read())
            if r.status == 200:
                return f"{page}#ticket={d['ticket']}"
        except (OSError, http.client.HTTPException, ValueError):
            pass
        finally:
            con.close()
    return f"{page}#token={cfg['token']}"


TICKET_TTL = 120  # секунд: браузер может впервые создавать свой профиль
TICKETS: dict[str, float] = {}


def new_ticket() -> str:
    now = time.monotonic()
    for t, until in list(TICKETS.items()):
        if until < now:
            TICKETS.pop(t, None)
    ticket = secrets.token_urlsafe(24)
    TICKETS[ticket] = now + TICKET_TTL
    return ticket


def use_ticket(ticket) -> bool:
    return TICKETS.pop(str(ticket), 0) > time.monotonic()


def inside(path: Path, *folders: Path) -> bool:
    """Лежит ли путь в одной из папок. Сравниваются сами папки на диске: регистр, короткое имя, ссылка
    или сетевой путь к этому же ПК проверку не обходят."""
    for p in (path, *path.parents):
        for f in folders:
            try:
                if os.path.samefile(p, f):
                    return True
            except OSError:
                pass
    return False


APP: App


SECRET_RE = re.compile(r"(/mcp/[^/\s]+/|token=)[^/\s&\"?]+")


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # Телефон уснул или сменил сеть — это не ошибка хаба.
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = f"BlackFoxMultiHarness/{VERSION}"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # тише: только ошибки
        if not args or len(args) < 2 or str(args[1])[:1] not in ("4", "5"):
            return
        line = fmt % args
        # MCP-клиенты сами прощупывают GET и OAuth-адреса: ответы 404/405 тут ожидаемы.
        if "/.well-known/" in line or (str(args[1]) == "405" and "/mcp/" in line):
            return
        line = SECRET_RE.sub(r"\1***", line)  # токен в журнал не пишем
        sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {line}\n")

    # ------------------------------------------------ ответы
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Harness-Token, Mcp-Session-Id, MCP-Protocol-Version")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")

    def send_json(self, obj, code: int = 200, headers: dict | None = None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def fail(self, code: int, msg: str):
        self.send_json({"error": msg}, code)

    def body(self) -> dict:
        raw = self._raw
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}

    # ------------------------------------------------ защита
    def client_ip(self):
        return ipaddress.ip_address(self.client_address[0].split("%")[0])

    def allowed_net(self) -> bool:
        ip = self.client_ip()
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        return any(ip in n for n in ALLOWED_NETS)

    def authed(self, qs: dict) -> bool:
        tok = (self.headers.get("X-Harness-Token") or (qs.get("token") or [""])[0]).encode("utf-8", "replace")
        self.owner = bool(APP.owner_key) and secrets.compare_digest(tok, APP.owner_key.encode("utf-8"))
        return self.owner or secrets.compare_digest(tok, APP.cfg["token"].encode("utf-8"))

    # ------------------------------------------------ маршрутизация
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method: str):
        # Тело читаем всегда: иначе после отказа оно останется в keep-alive соединении.
        n = int(self.headers.get("Content-Length") or 0)
        if n > 4_000_000:
            self.close_connection = True
            return self.fail(413, "слишком большое сообщение")
        self._raw = self.rfile.read(n) if n > 0 else b""
        if not self.allowed_net():
            return self.fail(403, "адрес вне домашней сети и Tailscale")
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        parts = [p for p in u.path.split("/") if p]
        try:
            if parts[:1] == ["mcp"]:
                return self.mcp(method, parts)
            if not parts or parts[0] != "api":
                return self.static(u.path)
            if parts[1:2] == ["health"]:
                # features — чтобы панель знала возможности хаба и не стучалась в старый
                return self.send_json({"name": "BlackFox Multi-Harness", "version": VERSION,
                                       "features": ["apps"] + (["owner-key"] if APP.owner_key else [])})
            if parts[1:] == ["ticket", "use"] and method == "POST":
                b = self.body()
                if not self.client_ip().is_loopback or not isinstance(b, dict) or not use_ticket(b.get("ticket")):
                    return self.fail(401, "окно уже открывали по этой ссылке или она устарела")
                return self.send_json({"token": APP.owner_key})
            if not self.authed(qs):
                return self.fail(401, "нужен токен хаба")
            return self.api(method, parts[1:], qs)
        except KeyError as e:
            return self.fail(404, str(e).strip("'"))
        except NotOwner as e:
            return self.fail(403, str(e))
        except (ValueError, RuntimeError) as e:
            return self.fail(400, str(e))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return None
        except Exception as e:  # noqa: BLE001 — телефон должен получить ответ, а не обрыв
            import traceback
            traceback.print_exc()
            return self.fail(500, f"ошибка хаба: {e}")

    # ------------------------------------------------ статика
    def static(self, path: str):
        rel = path.lstrip("/") or "index.html"
        f = (WEB / rel).resolve()
        if not f.is_relative_to(WEB.resolve()) or not f.is_file():
            return self.fail(404, "нет файла")
        data = f.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(str(f))[0] or "application/octet-stream")
                         + ("; charset=utf-8" if f.suffix in (".html", ".js", ".css") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    # ------------------------------------------------ MCP
    def mcp(self, method: str, parts: list[str]):
        # /mcp/<client>/<token> — только с этого ПК: MCP нужен локальным CLI, а не сети.
        # Токен можно прислать и заголовком X-Harness-Token: тогда его нет в файле настроек клиента.
        if not self.client_ip().is_loopback:
            return self.fail(403, "MCP доступен только локально")
        token = parts[2] if len(parts) == 3 else self.headers.get("X-Harness-Token", "") if len(parts) == 2 else ""
        got = token.encode("utf-8", "replace")
        if not secrets.compare_digest(got, APP.cfg["token"].encode("utf-8")):
            if APP.owner_key and secrets.compare_digest(got, APP.owner_key.encode("utf-8")):
                return self.fail(401, "это ключ владельца, ИИ-клиентам он не подходит: с ним агент одобрял бы свои "
                                      "просьбы сам. Нужен mcp_token из вывода python hub\\harness_hub.py --print-pair")
            return self.fail(401, "неверный токен MCP")
        client = parts[1]
        if method == "GET":
            self.send_response(405)
            self.send_header("Allow", "POST")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if method == "DELETE":
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        msg = self.body()
        sid = self.headers.get("Mcp-Session-Id") or secrets.token_hex(8)
        if isinstance(msg, list):
            out = [r for r in (APP.mcp.handle(m, client) for m in msg) if r]
        else:
            out = APP.mcp.handle(msg, client)
        if not out:
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.send_header("Mcp-Session-Id", sid)
            self.end_headers()
            return
        self.send_json(out, headers={"Mcp-Session-Id": sid})

    # ------------------------------------------------ API
    def api(self, method: str, p: list[str], qs: dict):
        st, eng, reg, cfg = APP.store, APP.engine, APP.reg, APP.cfg
        b = self.body() if method == "POST" else {}
        head = p[0] if p else ""

        if p == ["ticket"] and method == "POST":
            if not self.owner:
                raise NotOwner("открыть окно с правами владельца", "откройте его через router_app.ps1")
            return self.send_json({"ticket": new_ticket()})

        if head == "state" and method == "GET":
            art_cnt = (st.one("SELECT COUNT(*) AS c FROM artifacts") or {}).get("c", 0)
            return self.send_json({
                "version": VERSION, "adapters": [a.public() for a in reg.all()],
                "sessions": st.sessions("solo"), "rooms": st.rooms(),
                "artifacts_count": art_cnt,
                "config": {k: cfg[k] for k in ("default_cwd", "workspaces", "open_on_pc", "port", "autonomy")},
                "pair": APP.pair_info()})

        if head == "busy" and method == "GET":  # лёгкий опрос для фоновой службы на телефоне
            busy = [{"id": s["id"], "title": s["title"] or s["adapter"], "status": s["status"]}
                    for s in st.sessions("solo") if s["status"] in ("running", "queued")]
            busy += [{"id": r["id"], "title": r["title"], "status": r["status"]}
                     for r in st.rooms() if r["status"] == "running"]
            return self.send_json({"busy": busy})

        if head == "config" and method == "POST":
            if "autonomy" in b:
                if b["autonomy"] not in ("off", "auto", "full"):
                    raise ValueError("autonomy: off, auto или full")
                cfg["autonomy"] = b["autonomy"]
            for k in ("default_cwd", "workspaces", "open_on_pc"):
                if k in b:
                    cfg[k] = b[k]
            if cfg["default_cwd"] not in cfg["workspaces"]:
                cfg["workspaces"].insert(0, cfg["default_cwd"])
            save_config(cfg)
            return self.send_json({"ok": True})

        if head == "router":
            return self.router_api(method, p[1:], qs, b)
        if head == "apps":
            return self.apps_api(method, p[1:], b)

        if head == "cloud":  # агент Claude Platform: настройки, проверка, environment
            cl = eng.cloud
            sub = p[1] if len(p) > 1 else ""
            if method == "GET" and not sub:
                return self.send_json(cl.status())
            if method == "POST" and not sub:
                return self.send_json(cl.update(b))
            if method == "POST" and sub == "check":
                return self.send_json(cl.check())
            if method == "POST" and sub == "environment":
                return self.send_json(cl.create_environment())

        if head == "adapters":
            if p[1:] == ["reload"] and method == "POST":
                reg.reload()
            return self.send_json([a.public() for a in reg.all()])

        if head == "mcp":
            if p[1:] == ["status"]:
                ids = [a.id for a in reg.all() if a.enabled and not a.cloud and a.binary()]
                res = [None] * len(ids)

                def chk(i, aid):
                    res[i] = eng.mcp_status(aid)
                ts = [threading.Thread(target=chk, args=(i, a)) for i, a in enumerate(ids)]
                [t.start() for t in ts]
                [t.join(60) for t in ts]
                return self.send_json([r for r in res if r])
            if p[1:] == ["register"] and method == "POST":
                ids = [a.id for a in reg.all() if a.enabled and not a.cloud and a.binary()] if b.get("adapter") in (None, "all") else [b["adapter"]]
                return self.send_json([eng.mcp_register(a, remove=bool(b.get("remove"))) for a in ids])

        if head == "sessions":
            if len(p) == 1:
                if method == "GET":
                    return self.send_json(st.sessions("solo"))
                if method == "POST":
                    ad = reg.get(b["adapter"])
                    if not ad.binary():
                        raise RuntimeError(f"{ad.name} не установлен на ПК")
                    cwd = b.get("cwd") or cfg["default_cwd"]
                    if not os.path.isdir(cwd):
                        raise ValueError(f"нет папки {cwd}")
                    s = st.create_session(ad.id, cwd, b.get("title", ""), b.get("options") or {})
                    opened = None
                    if b.get("open_pc", cfg.get("open_on_pc", True)):
                        try:
                            opened = eng.open_on_pc(s["id"], "viewer")
                        except Exception as e:  # noqa: BLE001
                            st.add_event(f"s:{s['id']}", "error", f"Не удалось открыть на ПК: {e}", session_id=s["id"])
                    if b.get("text"):
                        eng.enqueue(s["id"], b["text"])
                    return self.send_json({"session": s, "opened": opened})
            sid = p[1]
            s = st.session(sid)
            if not s:
                raise KeyError("нет такой сессии")
            act = p[2] if len(p) > 2 else ""
            if method == "GET" and not act:
                return self.send_json({"session": s, "events": st.events(f"s:{sid}", int((qs.get("since") or ["0"])[0]))})
            if method == "DELETE":
                eng.stop(sid)
                st.delete_session(sid)
                return self.send_json({"ok": True})
            if act == "send":
                eng.enqueue(sid, b["text"], b.get("author", "user"))
                return self.send_json({"ok": True})
            if act == "stop":
                return self.send_json({"stopped": eng.stop(sid)})
            if act == "options":
                fields = {}
                if "options" in b:
                    fields["options"] = b["options"]
                if b.get("cwd"):
                    fields["cwd"] = b["cwd"]
                if "title" in b:
                    fields["title"] = b["title"]
                if b.get("reset"):
                    fields["native_id"] = None
                return self.send_json(st.update_session(sid, **fields))
            if act == "open":
                return self.send_json({"opened": eng.open_on_pc(sid, b.get("how", "viewer"))})

        if head == "rooms":
            if len(p) == 1:
                if method == "GET":
                    return self.send_json(st.rooms())
                if method == "POST":
                    agents = [a for a in b.get("agents", []) if a in reg.adapters]
                    if not agents:
                        raise ValueError("выберите хотя бы одного агента")
                    cwd = b.get("cwd") or cfg["default_cwd"]
                    if not os.path.isdir(cwd):
                        raise ValueError(f"нет папки {cwd}")
                    r = st.create_room(b.get("title") or "Совместная работа", cwd, b.get("mode", "round"), agents,
                                       b.get("options") or {})
                    if b.get("open_pc"):
                        eng.open_room_on_pc(r["id"])
                    if b.get("text"):
                        eng.room_post_user(r["id"], b["text"])
                    return self.send_json({"room": r})
            rid = p[1]
            r = st.room(rid)
            if not r:
                raise KeyError("нет такой комнаты")
            act = p[2] if len(p) > 2 else ""
            if method == "GET" and not act:
                members = st.q("SELECT id, adapter, native_id, status FROM sessions WHERE room_id=?", (rid,))
                return self.send_json({"room": r, "events": st.events(f"r:{rid}", int((qs.get("since") or ["0"])[0])),
                                       "tasks": st.tasks(rid), "members": members, "timers": st.timers(rid)})
            # Ручное управление: сообщения, таймеры, ход вне очереди, цепочка.
            if act == "events" and len(p) == 4:
                eid = int(p[3])
                if method == "DELETE":
                    return self.send_json(eng.room_edit_event(rid, eid, None))
                if method == "POST":
                    return self.send_json(eng.room_edit_event(rid, eid, b.get("text", "")))
            if act == "timers":
                if method == "GET":
                    return self.send_json(st.timers(rid))
                if method == "POST" and len(p) == 3:
                    return self.send_json(eng.add_timer(rid, b.get("spec") or b))
                if method == "DELETE" and len(p) == 4:
                    st.timer_delete(p[3])
                    return self.send_json({"ok": True})
            if act == "turn" and method == "POST":
                eng.room_turn_now(rid, b.get("agents") or [], b.get("text", ""))
                return self.send_json({"ok": True})
            if act == "chain" and method == "POST":
                eng.room_chain_now(rid, b.get("spec"), b.get("text", ""))
                return self.send_json({"ok": True})
            if method == "DELETE" and not act:
                eng.room_stop_all(rid)
                st.delete_room(rid)
                return self.send_json({"ok": True})
            if act == "send":
                eng.room_post_user(rid, b["text"])
                return self.send_json({"ok": True})
            if act == "stop":
                eng.room_stop_all(rid)
                return self.send_json({"ok": True})
            if act == "open":
                eng.open_room_on_pc(rid)
                return self.send_json({"ok": True})
            if act == "settings":
                fields = {k: b[k] for k in ("title", "mode", "agents", "options") if k in b}
                if "agents" in fields:
                    fields["agents"] = [a for a in dict.fromkeys(fields["agents"]) if a in reg.adapters]
                    if not fields["agents"]:
                        raise ValueError("в комнате должен остаться хотя бы один агент")
                agents_now = fields.get("agents", r["agents"])
                if "options" in fields:
                    opts = dict(fields["options"] or {})
                    if opts.get("chain"):
                        opts["chain"] = chains.normalize_chain(opts["chain"], agents_now)
                    fields["options"] = opts
                if fields.get("mode") == "chain" and not (fields.get("options") or r["options"]).get("chain"):
                    raise ValueError("для режима «Своя цепочка» сначала соберите цепочку")
                out = st.update_room(rid, **fields)
                if "options" in fields:
                    eng.room_apply_members(rid)
                return self.send_json(out)
            if act == "export-memory":
                items = st.memory_search("", 200)
                return self.send_json({"files": eng.export_memory(rid, items, r["cwd"])})

        if head == "chains":  # сохранённые цепочки-шаблоны
            if method == "GET":
                return self.send_json(st.chains())
            if method == "POST":
                spec = b.get("spec") or {}
                agents = chains.chain_agents(spec)
                spec = chains.normalize_chain(spec, [a for a in agents if a in reg.adapters] or agents)
                title = (b.get("title") or "").strip() or "Цепочка"
                return self.send_json(st.chain_save(title[:120], spec, b.get("id", "")))
            if method == "DELETE" and len(p) == 2:
                st.chain_delete(p[1])
                return self.send_json({"ok": True})

        if head == "memory":
            if method == "GET":
                return self.send_json(st.memory_search((qs.get("q") or [""])[0], 200))
            if method == "POST" and len(p) == 1:
                return self.send_json(st.memory_save(b["text"], b.get("key", ""), b.get("tags", ""), author="user"))
            if method == "DELETE" and len(p) == 2:
                st.memory_delete(int(p[1]))
                return self.send_json({"ok": True})
            if p[1:] == ["export"] and method == "POST":
                cwd = b.get("cwd") or cfg["default_cwd"]
                return self.send_json({"files": eng.export_memory(None, st.memory_search("", 200), cwd)})

        if head == "artifacts":
            if len(p) == 1:
                if method == "GET":
                    return self.send_json(st.artifacts(
                        query=(qs.get("q") or [""])[0],
                        agent=(qs.get("agent") or [""])[0],
                        kind=(qs.get("kind") or [""])[0],
                        scope=(qs.get("scope") or [""])[0],
                        room_id=(qs.get("room_id") or [""])[0],
                        limit=min(int((qs.get("limit") or ["120"])[0]), 300),
                    ))
                if method == "POST":
                    content = b.get("content", "")
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError("пустое содержимое артефакта")
                    kind, lang = detect_kind(b.get("language", ""), content, b.get("file_path", ""), b.get("kind", ""))
                    title = (b.get("title") or "").strip() or f"Артефакт ({kind})"
                    art = st.artifact_save(
                        title, content, kind=kind, language=lang,
                        source_agent=b.get("source_agent") or "user",
                        scope=b.get("scope", ""), session_id=b.get("session_id", ""),
                        room_id=b.get("room_id", ""), file_path=b.get("file_path", ""),
                        tags=b.get("tags", ""), meta=b.get("meta") or {},
                        artifact_id=b.get("id", ""), note=b.get("note", ""),
                    )
                    return self.send_json(art)
            sub = p[1]
            if sub == "discover" and method == "GET":
                return self.send_json(discover_native_artifacts(cfg.get("workspaces") or [cfg["default_cwd"]]))
            if sub == "import" and method == "POST":
                path_str = (b.get("path") or "").strip()
                if not path_str:
                    raise ValueError("нужен путь к файлу")
                if inside(Path(path_str).resolve(), DATA):
                    raise ValueError("данные хаба в артефакты не импортируются")
                info = read_artifact_file(path_str)
                art = st.artifact_save(
                    (b.get("title") or "").strip() or info["title"],
                    info["content"], kind=info["kind"], language=info["language"],
                    source_agent=b.get("agent") or "user",
                    scope=b.get("scope", ""), session_id=b.get("session_id", ""),
                    room_id=b.get("room_id", ""), file_path=info["file_path"],
                    tags=b.get("tags", ""), meta={**info.get("meta", {}), "origin": b.get("origin", "import")},
                    note=f"импорт из {os.path.basename(info['file_path'])}",
                )
                return self.send_json(art)
            if sub == "extract" and method == "POST":
                saved = eng.extract_from_scope(b.get("scope", ""), limit_events=int(b.get("limit") or 120))
                return self.send_json({"count": len(saved), "artifacts": [
                    {"id": a["id"], "title": a["title"], "kind": a["kind"], "source_agent": a["source_agent"]}
                    for a in saved
                ]})
            if sub == "diff" and method == "POST":
                if b.get("id") and b.get("v1") and b.get("v2"):
                    v1 = st.artifact_version_content(b["id"], int(b["v1"]))
                    v2 = st.artifact_version_content(b["id"], int(b["v2"]))
                    if not v1 or not v2:
                        raise KeyError("версия не найдена")
                    return self.send_json(make_diff(
                        v1["content"], v2["content"],
                        f"v{v1['version']} ({v1['author']})", f"v{v2['version']} ({v2['author']})",
                    ))
                a1 = st.artifact(b.get("a_id", ""))
                a2 = st.artifact(b.get("b_id", ""))
                if not a1 or not a2:
                    raise KeyError("артефакт не найден")
                return self.send_json(make_diff(
                    a1["content"], a2["content"],
                    f"{a1['title']} ({a1['source_agent']} v{a1['version']})",
                    f"{a2['title']} ({a2['source_agent']} v{a2['version']})",
                ))
            aid = sub
            art = st.artifact(aid)
            if not art:
                raise KeyError("артефакт не найден")
            act = p[2] if len(p) > 2 else ""
            if method == "GET" and not act:
                return self.send_json({"artifact": art, "versions": st.artifact_versions(aid)})
            if method == "DELETE" and not act:
                st.artifact_delete(aid)
                return self.send_json({"ok": True})
            if act == "version" and len(p) == 4 and method == "GET":
                ver = st.artifact_version_content(aid, int(p[3]))
                if not ver:
                    raise KeyError("версия не найдена")
                return self.send_json(ver)
            if act == "export" and method == "POST":
                cwd = b.get("cwd") or cfg["default_cwd"]
                if not os.path.isdir(cwd):
                    raise ValueError(f"нет папки {cwd}")
                raw_name = (b.get("filename") or art["title"] or aid).strip()
                safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", raw_name).strip(". ") or aid
                if "." not in safe_name:
                    ext_map = {"html": ".html", "svg": ".svg", "markdown": ".md", "plan": ".md",
                               "mermaid": ".mmd", "json": ".json", "diff": ".diff", "image": ".png"}
                    lang_ext = f".{art['language']}" if art.get("language") and len(art["language"]) <= 6 else ".txt"
                    safe_name += ext_map.get(art["kind"], lang_ext)
                dest = (Path(cwd) / safe_name).resolve()
                if not dest.is_relative_to(Path(cwd).resolve()):
                    raise ValueError("недопустимое имя файла")
                # Манифест решает, что запустится без вопроса, а в папке хаба лежат его код, панель и настройки:
                # иначе общий токен давал бы себе права владельца.
                # То же с папками самих программ: подменённый .exe запустился бы вместо настоящего.
                homes = [Path(m["exe"]).parent for m in APP.apps._load()[0] if m.get("exe")]
                if not self.owner and inside(dest, APP.apps.folder or apps_dir(), HUB_DIR.parent, DATA, *homes):
                    raise NotOwner("сохранять файлы в папку хаба и папки программ", "выберите другую папку")
                if art["kind"] == "image" and art["content"].startswith("data:"):
                    if dest.suffix.lower() not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".ico"):
                        raise ValueError(f"изображение не сохраняют с расширением {dest.suffix or 'без имени'}")
                    import base64
                    _, b64 = art["content"].split(",", 1)
                    dest.write_bytes(base64.b64decode(b64))
                else:
                    dest.write_text(art["content"], "utf-8")
                return self.send_json({"path": str(dest), "name": safe_name})
            if act == "send" and method == "POST":
                instruction = (b.get("instruction") or "").strip() or "Изучи этот артефакт, оцени его и предложи улучшения."
                src_label = art["source_agent"]
                fence_lang = art.get("language") or ("" if art["kind"] == "markdown" else art["kind"])
                if art["kind"] == "image":
                    payload = (f"{instruction}\n\n[Артефакт «{art['title']}» (изображение, id: {art['id']}, "
                               f"источник: {src_label}, файл: {art.get('file_path') or 'в базе хаба'})]")
                else:
                    body_text = art["content"][:28000]
                    payload = (f"{instruction}\n\n"
                               f"--- Артефакт: {art['title']} (id: {art['id']}, тип: {art['kind']}, "
                               f"создан: {src_label}, v{art['version']}) ---\n"
                               f"```{fence_lang}\n{body_text}\n```\n"
                               f"(При обновлении можешь сохранить новую версию через MCP artifact_save с id=\"{art['id']}\".)")
                target_type = b.get("target_type", "new_session")
                if target_type == "session":
                    sid = b.get("target_id", "")
                    if not st.session(sid):
                        raise KeyError("сессия не найдена")
                    eng.enqueue(sid, payload)
                    return self.send_json({"kind": "s", "id": sid})
                if target_type == "room":
                    rid = b.get("target_id", "")
                    if not st.room(rid):
                        raise KeyError("комната не найдена")
                    eng.room_post_user(rid, payload)
                    return self.send_json({"kind": "r", "id": rid})
                ad = reg.get(b["adapter"])
                if not ad.binary():
                    raise RuntimeError(f"{ad.name} не установлен на ПК")
                cwd = b.get("cwd") or cfg["default_cwd"]
                if not os.path.isdir(cwd):
                    raise ValueError(f"нет папки {cwd}")
                s = st.create_session(ad.id, cwd, title=f"Артефакт: {art['title'][:55]}", options=b.get("options") or {})
                if b.get("open_pc", False):
                    try:
                        eng.open_on_pc(s["id"], "viewer")
                    except Exception:  # noqa: BLE001
                        pass
                eng.enqueue(s["id"], payload)
                return self.send_json({"kind": "s", "id": s["id"], "session": s})

        if head == "fs" and method == "GET":
            path = (qs.get("path") or [""])[0]
            want_files = (qs.get("files") or ["0"])[0] in ("1", "true")
            if not path:
                import string
                drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.isdir(f"{d}:\\")]
                return self.send_json({"path": "", "dirs": drives, "files": []})
            if not os.path.isdir(path):
                raise ValueError("нет папки")
            dirs = []
            files = []
            try:
                for e in sorted(os.scandir(path), key=lambda e: e.name.lower()):
                    if e.name.startswith(("$", ".")):
                        continue
                    if e.is_dir():
                        dirs.append(e.name)
                    elif want_files and e.is_file():
                        try:
                            files.append({"name": e.name, "size": e.stat().st_size})
                        except OSError:
                            pass
            except PermissionError:
                pass
            return self.send_json({"path": os.path.abspath(path), "parent": os.path.dirname(os.path.abspath(path)),
                                   "dirs": dirs[:400], "files": files[:250]})

        if head == "stream" and method == "GET":
            return self.stream(set(((qs.get("scopes") or ["sessions,rooms"])[0]).split(",")))

        raise KeyError(f"нет маршрута /{'/'.join(p)}")

    # ------------------------------------------------ роутер
    def router_api(self, method: str, p: list[str], qs: dict, b: dict):
        r = APP.router
        sub = p[0] if p else ""

        def need_owner(what: str):
            if not self.owner:
                raise NotOwner(what, "откройте окно «Роутер» через router_app.ps1")

        if not sub and method == "GET":
            # owner — чтобы панель не предлагала кнопки, на которые хаб ответит отказом
            return self.send_json(r.overview() | {"owner": self.owner})
        if sub == "config" and method == "POST":
            need_owner("менять доступ к роутеру")  # здесь и адрес, куда уходит пароль, и политика подтверждений
            return self.send_json(r.configure(b.get("host"), b.get("username"), b.get("password"), b.get("policy")))
        if sub == "connect" and method == "POST":
            return self.send_json({"firmware": r.read("firmware", fresh=True), "kind": r.client_kind})
        if sub == "read" and len(p) == 2 and method == "GET":
            return self.send_json({"what": p[1], "data": r.read(p[1], bool((qs.get("fresh") or [""])[0]))})
        if sub == "raw" and method == "POST":
            return self.send_json(r.raw_read(b.get("path", ""), b.get("data") or "operation=read"))
        if sub == "cluster" and method == "GET":
            return self.send_json(r.cluster())
        if sub == "nodes" and method == "POST":
            return self.send_json(r.set_nodes(b.get("nodes") or []))
        if sub == "action" and method == "POST":
            need_owner("менять настройки роутера")
            return self.send_json(r.submit(b.get("action", ""), b.get("params") or {}, by="user", human=True))
        if sub == "cloud" and method == "POST":
            en = b.get("enabled")
            if en or b.get("issue"):  # закрыть вход и отозвать токен можно и без ключа
                need_owner("открывать роутер облачным ИИ")
            return self.send_json(r.cloud_config(None if en is None else bool(en), b.get("issue", ""),
                                                 b.get("revoke", "")))
        if sub == "decide" and len(p) == 2 and method == "POST":
            approve = b.get("approve") is True
            if approve:  # отклонить может любой, как и просьбу о запуске программы
                need_owner("разрешать изменения роутера")
            return self.send_json(r.decide(p[1], approve, by="user" if self.owner else "shared-token"))
        raise KeyError(f"нет маршрута /router/{'/'.join(p)}")

    # ------------------------------------------------ программы на ПК
    def apps_api(self, method: str, p: list[str], b: dict):
        a = APP.apps
        if not isinstance(b, dict):
            raise ValueError("нужен объект JSON")
        if not p and method == "GET":
            return self.send_json(a.list())
        if p == ["requests"] and method == "GET":
            # owner — чтобы панель не предлагала кнопки, на которые хаб ответит отказом
            return self.send_json(a.inbox() | {"owner": self.owner})
        if len(p) == 3 and p[0] == "requests" and p[2] == "decide" and method == "POST":
            return self.send_json(a.decide(p[1], b.get("approve") is True, owner=self.owner))
        if len(p) == 2 and p[1] == "launch" and method == "POST":
            # только id из адреса: путь и аргументы программы снаружи не принимаются
            if set(b) - {"confirm"}:
                raise ValueError("в запросе может быть только confirm")
            return self.send_json(a.launch(p[0], b.get("confirm") is True, owner=self.owner))
        raise KeyError(f"нет маршрута /apps/{'/'.join(p)}")

    # ------------------------------------------------ SSE
    def stream(self, scopes: set[str]):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self._cors()
        self.end_headers()
        sub, q = APP.store.bus.subscribe(scopes)
        try:
            self.wfile.write(b"retry: 3000\n\n: hello\n\n")
            self.wfile.flush()
            while True:
                try:
                    item = q.get(timeout=15)
                    self.wfile.write(b"data: " + json.dumps(item, ensure_ascii=False).encode("utf-8") + b"\n\n")
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            APP.store.bus.unsubscribe(sub)
            self.close_connection = True


# ------------------------------------------------------------------ вход для облачных ИИ
class CloudHandler(BaseHTTPRequestHandler):
    """MCP только с инструментами роутера для ChatGPT, Claude.ai, Mistral и т. п.

    Слушает лишь 127.0.0.1: снаружи до него доходят только через туннель (Tailscale Funnel по пути
    /router-mcp). Токен — в пути (/router-mcp/<токен>, для коннекторов без заголовков) или в
    Authorization: Bearer. Свой токен у каждого облачного клиента, его можно отозвать в приложении.
    """
    server_version = "BlackFoxRouter"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    RATE = {True: (120, []), False: (20, [])}  # запросов в минуту: с верным токеном / без
    RATE_LOCK = threading.Lock()

    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, *_a):  # пути содержат токены: не пишем их никуда
        pass

    def limited(self, ok: bool) -> bool:
        lim, hits = self.RATE[ok]
        now = time.monotonic()
        with self.RATE_LOCK:
            hits[:] = [t for t in hits if t > now - 60]
            if len(hits) >= lim:
                return True
            hits.append(now)
        return False

    def audit(self, client: str, status: int, tool: str = ""):
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "client": client or "-", "status": status, "tool": tool}
        try:
            f = DATA / "router_cloud.log"
            if f.exists() and f.stat().st_size > 1_000_000:
                f.replace(f.with_suffix(".prev.log"))
            with f.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def reply(self, code: int, obj=None, headers: dict | None = None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8") if obj is not None else b""
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if body:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def handle_any(self):
        parts = [x for x in urllib.parse.urlparse(self.path).path.split("/") if x]
        if parts[:1] == ["router-mcp"]:
            parts = parts[1:]
        token = parts[0] if len(parts) == 1 else ""
        if len(parts) > 1:
            return self.reply(404)
        auth = (self.headers.get("Authorization") or "").strip()
        if not token and auth[:7].lower() == "bearer ":
            token = auth[7:].strip()
        client = APP.router.cloud_client(token)
        if self.limited(bool(client)):
            return self.reply(429, headers={"Retry-After": "60"})
        if not client:
            self.audit("", 401)
            return self.reply(401, {"jsonrpc": "2.0", "id": None,
                                    "error": {"code": -32600, "message": "нужен токен BlackFox Router"}},
                              {"WWW-Authenticate": 'Bearer realm="BlackFox Router"'})
        if self.command == "DELETE":
            return self.reply(204)
        if self.command != "POST":
            return self.reply(405, headers={"Allow": "POST"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.reply(400)
        if not 0 < n <= 256_000 or self.headers.get("Transfer-Encoding"):
            return self.reply(413 if n > 256_000 else 400)
        try:
            msg = json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self.reply(400)
        msgs = msg if isinstance(msg, list) else [msg]
        if not msgs or len(msgs) > 20 or not all(isinstance(m, dict) for m in msgs):
            return self.reply(400)
        who = f"cloud:{client}"
        out = [r for r in (APP.mcp.handle(m, who, router_only=True) for m in msgs) if r]
        tool = ",".join(str((m.get("params") or {}).get("name", ""))[:40] for m in msgs if m.get("method") == "tools/call")
        self.audit(client, 200 if out else 202, tool)
        sid = self.headers.get("Mcp-Session-Id") or secrets.token_hex(8)
        if not out:
            return self.reply(202, headers={"Mcp-Session-Id": sid})
        return self.reply(200, out if isinstance(msg, list) else out[0], {"Mcp-Session-Id": sid})

    do_GET = do_POST = do_DELETE = do_HEAD = do_PUT = do_OPTIONS = handle_any


def start_cloud_listener(port: int) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), CloudHandler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, name="router-cloud", daemon=True).start()


def main():
    global APP
    ap = argparse.ArgumentParser(description="BlackFox Multi-Harness hub")
    ap.add_argument("--port", type=int)
    ap.add_argument("--print-pair", action="store_true",
                    help="напечатать адрес, token для телефона и панели, mcp_token для ИИ-клиентов и выйти")
    ap.add_argument("--router-url", action="store_true", help="напечатать адрес окна «Роутер» и выйти")
    ap.add_argument("--wait", type=float, default=0, help="сколько секунд ждать хаб, который только запускается")
    args = ap.parse_args()
    if args.print_pair or args.router_url:  # без открытия базы: не мешает уже запущенному хабу
        cfg = pair_config(args.port, args.wait)
        if args.router_url:
            url = router_url(cfg, args.wait)
            if not url:
                sys.exit("хаб не запущен: start_hub.ps1")
            print(url)
        else:
            print(json.dumps(pair_info(cfg, pair_key(cfg, args.wait)), ensure_ascii=False))
        return
    APP = App(args.port)
    pair = APP.pair_info()
    srv = Server(("0.0.0.0", APP.cfg["port"]), Handler)
    try:
        start_cloud_listener(int(APP.cfg.get("router_cloud_port", 5834)))
    except OSError as e:
        print(f"  вход облачных ИИ для роутера не поднят: {e}", flush=True)
    print(f"BlackFox Multi-Harness {VERSION} — порт {APP.cfg['port']}")
    for u in pair["urls"]:
        print(f"  {u}")
    print(f"  клиенты: {', '.join(a.id + ('' if a.binary() else ' (нет)') for a in APP.reg.all() if a.enabled)}",
          flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
