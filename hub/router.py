"""BlackFox Router — управление домашним роутером TP-Link из хаба и через ИИ.

Роутер (Archer BE220 — класс BE3600 — и другие с веб-API LuCI «stok») говорит на том же протоколе,
что и его веб-интерфейс: вход по RSA, дальше каждый запрос шифруется AES и подписывается.
Сам протокол реализует библиотека tplinkrouterc6u; здесь — всё, что нужно поверх неё:

* одна долгая сессия на хаб (роутер держит только одного администратора) и пауза после неудачного входа,
  чтобы не довести роутер до блокировки по числу попыток;
* пароль хранится зашифрованным Windows DPAPI: расшифровать его может только эта учётная запись этого ПК;
* каталог действий с уровнем риска; ИИ не меняет настройки сам, а предлагает изменение,
  и человек подтверждает его в приложении (ПК или телефон). Чтение — без подтверждения;
* журнал: кто предложил, кто подтвердил, что вернул роутер, и снимок таблицы до изменения;
* инвентарь узлов кластера (MAC → имя, роль, желаемый IP) и сверка с резервированиями DHCP.
"""
from __future__ import annotations

import base64
import dataclasses
import enum
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")

# --------------------------------------------------------------------------- DPAPI


def _dpapi(data: bytes, protect: bool) -> bytes:
    """CryptProtectData / CryptUnprotectData для текущего пользователя Windows."""
    if sys.platform != "win32":
        raise RuntimeError("хранение пароля через DPAPI доступно только в Windows")
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    entropy_raw = b"BlackFoxRouter/1"
    ebuf = ctypes.create_string_buffer(entropy_raw, len(entropy_raw))
    entropy = Blob(len(entropy_raw), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(src), None, ctypes.byref(entropy), None, None, 0x1, ctypes.byref(out))  # UI_FORBIDDEN
    if not ok:
        raise RuntimeError("DPAPI не смог обработать пароль")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def seal(secret: str) -> str:
    return base64.b64encode(_dpapi(secret.encode("utf-8"), True)).decode()


def unseal(sealed: str) -> str:
    return _dpapi(base64.b64decode(sealed), False).decode("utf-8")


# --------------------------------------------------------------------------- данные → JSON


def plain(obj):
    """Датаклассы библиотеки (поля _macaddr, IPv4Address, Enum…) → обычный JSON."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        out = {}
        for f in dataclasses.fields(obj):
            if f.name.startswith("__"):
                continue
            out[f.name.lstrip("_")] = plain(getattr(obj, f.name))
        return out
    if isinstance(obj, enum.Enum):
        return obj.value
    if isinstance(obj, (list, tuple, set)):
        return [plain(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): plain(v) for k, v in obj.items()}
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    return str(obj)


def norm_mac(mac: str) -> str:
    mac = (mac or "").strip()
    if not MAC_RE.match(mac):
        raise ValueError(f"неверный MAC: {mac!r}")
    return mac.replace(":", "-").upper()


def check_ip(ip: str) -> str:
    try:
        return str(ipaddress.IPv4Address((ip or "").strip()))
    except ValueError:
        raise ValueError(f"неверный IPv4: {ip!r}") from None


def as_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("1", "true", "on", "yes", "да")


# --------------------------------------------------------------------------- каталог


@dataclasses.dataclass
class Action:
    name: str
    title: str
    risk: str  # low — обратимо и не рвёт связь; high — может отключить сеть или ПК от роутера
    params: dict
    required: tuple = ()
    snapshot: str = ""  # что прочитать до изменения, чтобы было из чего откатить


ACTIONS: dict[str, Action] = {a.name: a for a in [
    Action("reservation_add", "Закрепить IP за устройством (DHCP-резервирование)", "low",
           {"mac": "MAC устройства", "ip": "IPv4 в сети роутера", "comment": "подпись (имя узла)"},
           ("mac", "ip"), "reservations"),
    Action("reservation_update", "Изменить резервирование", "low",
           {"mac": "текущий MAC", "new_mac": "новый MAC", "ip": "новый IP", "comment": "подпись",
            "enable": "true/false"}, ("mac",), "reservations"),
    Action("reservation_delete", "Удалить резервирование", "low", {"mac": "MAC"}, ("mac",), "reservations"),
    Action("port_forward_add", "Проброс порта (виртуальный сервер)", "high",
           {"name": "имя правила", "external_port": "порт или диапазон 8000-8010",
            "internal_port": "порт или диапазон", "ip": "IP внутри сети", "protocol": "TCP|UDP|ALL",
            "enable": "true/false"}, ("name", "external_port", "internal_port", "ip"), "port_forwards"),
    Action("port_forward_update", "Изменить проброс порта", "high",
           {"name": "имя правила", "new_name": "", "external_port": "", "internal_port": "", "ip": "",
            "protocol": "", "enable": "true/false"}, ("name",), "port_forwards"),
    Action("port_forward_delete", "Удалить проброс порта", "low", {"name": "имя правила"}, ("name",),
           "port_forwards"),
    Action("block_device", "Заблокировать устройство (чёрный список доступа)", "high",
           {"mac": "MAC", "name": "подпись"}, ("mac",), "blocked"),
    Action("unblock_device", "Снять блокировку устройства", "low", {"mac": "MAC"}, ("mac",), "blocked"),
    Action("wifi_set", "Включить или выключить сеть Wi-Fi", "high",
           {"band": "host_2g|host_5g|host_6g|guest_2g|guest_5g|guest_6g|iot_2g|iot_5g|iot_6g",
            "enable": "true/false"}, ("band", "enable"), "wifi"),
    Action("dhcp_server", "Включить или выключить DHCP-сервер", "high", {"enable": "true/false"}, ("enable",),
           "ipv4"),
    Action("vpn_server", "Включить или выключить VPN-сервер роутера", "high",
           {"vpn": "OPEN_VPN|PPTP_VPN|IPSEC", "enable": "true/false"}, ("vpn", "enable"), "vpn"),
    Action("device_isolation", "Изоляция устройств друг от друга", "high", {"enable": "true/false"},
           ("enable",), ""),
    Action("reboot", "Перезагрузить роутер (сеть пропадёт на ~2,5 мин)", "high", {}, (), ""),
    Action("raw_write", "Прямой запрос к веб-API роутера (запись)", "high",
           {"path": "например admin/firewall?form=xxx", "data": "operation=write&…"}, ("path", "data"), ""),
]}

READS = {
    "status": "сводка: WAN/LAN, загрузка ЦП и памяти, Wi-Fi, число клиентов",
    "clients": "подключённые устройства (MAC, IP, имя, диапазон Wi-Fi, сигнал, скорость)",
    "firmware": "модель и версия прошивки",
    "ipv4": "WAN и LAN IPv4, маска, DNS, состояние DHCP",
    "reservations": "закреплённые за MAC адреса (DHCP-резервирование)",
    "leases": "текущие аренды DHCP",
    "port_forwards": "проброс портов (виртуальные серверы)",
    "blocked": "заблокированные устройства",
    "access_control": "режим контроля доступа",
    "ports": "состояние Ethernet-портов (линк, скорость)",
    "vpn": "VPN-сервер и VPN-клиент",
    "wifi": "состояние сетей Wi-Fi по диапазонам",
}


class RouterError(RuntimeError):
    pass


# --------------------------------------------------------------------------- менеджер


class RouterManager:
    LOGIN_BACKOFF = (0, 15, 60, 300, 900)  # секунды после 0, 1, 2… неудачных входов подряд
    CACHE_TTL = 5.0

    def __init__(self, data_dir: Path, bus=None):
        self.file = data_dir / "router.json"
        self.log_file = data_dir / "router_log.jsonl"
        self.bus = bus
        self.lock = threading.RLock()
        self.client = None
        self.client_kind = ""
        self.fails = 0
        self.next_login = 0.0
        self.last_error = ""
        self.cache: dict[str, tuple[float, object]] = {}
        self.cfg = {"host": "http://192.168.0.1", "username": "admin", "password": "",
                    "policy": "approve_all", "nodes": [], "changes": [],
                    "cloud": {"enabled": False, "tokens": {}}}
        if self.file.exists():
            try:
                self.cfg.update(json.loads(self.file.read_text("utf-8")))
            except ValueError:
                pass
        self.cfg.setdefault("cloud", {"enabled": False, "tokens": {}})

    # ---------------------------------------------------------------- конфиг
    def _save(self) -> None:
        self.file.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=1), "utf-8")

    def public_config(self) -> dict:
        c = self.cfg
        return {"host": c["host"], "username": c["username"], "has_password": bool(c.get("password")),
                "policy": c["policy"], "nodes": c["nodes"],
                "cloud": {"enabled": c["cloud"]["enabled"], "clients": sorted(c["cloud"]["tokens"]),
                          "url": (self.public_base() + "/router-mcp") if self.public_base() else ""}}

    # ---------------------------------------------------------------- облачные ИИ
    def cloud_config(self, enabled: bool | None = None, issue: str = "", revoke: str = "") -> dict:
        """Вход для облачных ИИ (ChatGPT, Claude.ai, Mistral…): у каждого свой токен.
        Токен показывается один раз — при выдаче; храним только его SHA-256."""
        out = {}
        with self.lock:
            cl = self.cfg["cloud"]
            if enabled is not None:
                cl["enabled"] = bool(enabled)
            if issue:
                name = re.sub(r"[^a-z0-9_\-]", "", issue.lower())[:24]
                if not name:
                    raise ValueError("имя клиента: латиница и цифры, например chatgpt")
                tok = "bfr_" + secrets.token_urlsafe(24)
                cl["tokens"][name] = hashlib.sha256(tok.encode()).hexdigest()
                out = {"client": name, "token": tok}
            if revoke:
                cl["tokens"].pop(revoke, None)
            self._save()
        return {**self.public_config()["cloud"], **out}

    _public_base = None

    def public_base(self) -> str:
        """Публичный адрес ПК в Tailscale (https://<имя>.ts.net) — для адреса коннектора."""
        if self._public_base is None:
            import subprocess
            try:
                out = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True,
                                     timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
                dns = (json.loads(out).get("Self") or {}).get("DNSName", "").rstrip(".")
                RouterManager._public_base = f"https://{dns}" if dns else ""
            except (OSError, ValueError, subprocess.SubprocessError):
                RouterManager._public_base = ""
        return self._public_base

    def cloud_client(self, token: str) -> str:
        """Имя облачного клиента по токену или пустая строка."""
        cl = self.cfg["cloud"]
        if not cl["enabled"] or not token:
            return ""
        h = hashlib.sha256(token.encode()).hexdigest()
        for name, want in cl["tokens"].items():
            if hmac.compare_digest(h, want):
                return name
        return ""

    def configure(self, host: str | None = None, username: str | None = None, password: str | None = None,
                  policy: str | None = None) -> dict:
        with self.lock:
            if host is not None:
                host = host.strip().rstrip("/")
                if not re.match(r"^https?://[\w.\-]+(:\d+)?$", host):
                    raise ValueError("адрес роутера: http://192.168.0.1")
                self.cfg["host"] = host
            if username is not None:
                self.cfg["username"] = username.strip() or "admin"
            if password:
                self.cfg["password"] = seal(password)
            if policy is not None:
                if policy not in ("approve_all", "auto_low"):
                    raise ValueError("policy: approve_all или auto_low")
                self.cfg["policy"] = policy
            self._save()
            self._drop_session()
            self.fails, self.next_login = 0, 0.0
        return self.public_config()

    # ---------------------------------------------------------------- сессия
    def _drop_session(self) -> None:
        if self.client is not None:
            try:
                self.client.logout()
            except Exception:  # noqa: BLE001 — сессия могла уже истечь
                pass
        self.client = None
        self.cache.clear()

    def _connect(self):
        try:
            from tplinkrouterc6u import TplinkRouterProvider
        except ImportError:
            raise RouterError("не установлена библиотека протокола: pip install tplinkrouterc6u") from None
        if not self.cfg.get("password"):
            raise RouterError("пароль роутера не задан: откройте «Роутер» в приложении и введите его")
        wait = self.next_login - time.time()
        if wait > 0:
            raise RouterError(f"пауза после неудачного входа ещё {int(wait)} с (защита от блокировки роутером)")
        try:
            # get_client_safe: протокол определяется без пароля, вход — ровно одна попытка.
            client = TplinkRouterProvider.get_client_safe(
                self.cfg["host"], unseal(self.cfg["password"]), self.cfg["username"],
                verify_ssl=False, timeout=15)
        except Exception as e:  # noqa: BLE001
            self.fails += 1
            self.next_login = time.time() + self.LOGIN_BACKOFF[min(self.fails, len(self.LOGIN_BACKOFF) - 1)]
            self.last_error = str(e)[:300]
            raise RouterError(f"вход в роутер не удался: {self.last_error}") from None
        self.fails, self.next_login, self.last_error = 0, 0.0, ""
        self.client, self.client_kind = client, type(client).__name__
        return client

    def _run(self, fn, retry: bool = True):
        """Выполнить fn(client) под замком; при протухшей сессии — один повторный вход.
        Запись не повторяем (retry=False): после таймаута роутер мог её уже применить."""
        with self.lock:
            for attempt in ((0, 1) if retry else (1,)):
                client = self.client or self._connect()
                try:
                    return fn(client)
                except RouterError:
                    raise
                except Exception as e:  # noqa: BLE001
                    self.client = None
                    if attempt:
                        self.last_error = str(e)[:300]
                        raise RouterError(f"роутер ответил ошибкой: {self.last_error}") from None

    # ---------------------------------------------------------------- чтение
    def read(self, what: str, fresh: bool = False):
        if what not in READS:
            raise ValueError(f"нет раздела {what!r}; есть: {', '.join(READS)}")
        hit = self.cache.get(what)
        if hit and not fresh and time.time() - hit[0] < self.CACHE_TTL:
            return hit[1]
        val = plain(self._run(lambda c: self._read(c, what)))
        self.cache[what] = (time.time(), val)
        return val

    @staticmethod
    def _read(c, what: str):
        if what == "status":
            st = c.get_status()
            d = plain(st)
            d.pop("devices", None)
            return d
        if what == "clients":
            return c.get_status().devices
        if what == "firmware":
            return c.get_firmware()
        if what == "ipv4":
            return c.get_ipv4_status()
        if what == "reservations":
            return c.get_ipv4_reservations()
        if what == "leases":
            return c.get_ipv4_dhcp_leases()
        if what == "port_forwards":
            return c.get_ipv4_port_forwards()
        if what == "blocked":
            return c.get_blocked_devices()
        if what == "access_control":
            return c.get_access_control()
        if what == "ports":
            return c.get_port_status()
        if what == "vpn":
            out = {}
            for k, f in (("server", "get_vpn_status"), ("client", "get_vpn_client_status")):
                try:
                    out[k] = getattr(c, f)()
                except Exception as e:  # noqa: BLE001 — не на всех прошивках есть VPN-клиент
                    out[k] = {"error": str(e)[:200]}
            return out
        if what == "wifi":
            from tplinkrouterc6u import Connection
            out = {}
            for band in Connection:
                if band.is_host_wifi() or band.is_guest_wifi() or band.is_iot():
                    try:
                        out[band.value] = c.get_wifi(band)
                    except Exception:  # noqa: BLE001 — диапазона нет на этой модели
                        pass
            return out
        raise ValueError(what)

    def raw_read(self, path: str, data: str = "operation=read"):
        path = (path or "").lstrip("/")
        if not re.match(r"^[\w/\-]+(\?form=[\w\-]+)?$", path):
            raise ValueError("path вида admin/network?form=lan_ipv4")
        # Роутеру уходит разобранный здесь запрос, а не исходная строка: повтор operation, «;» или %-код
        # он мог бы прочитать иначе и выполнить запись без подтверждения.
        pairs = parse_qsl(str(data), keep_blank_values=True)
        ops = [v for k, v in pairs if k.strip().lower() == "operation"]
        if ops not in (["read"], ["load"]):
            raise ValueError("raw_read только для operation=read|load; запись — действие raw_write")
        return plain(self._run(lambda c: c.request(path, urlencode(pairs))))

    def overview(self) -> dict:
        """Состояние для приложения: без входа в роутер, если пароля нет."""
        out = {"config": self.public_config(), "connected": self.client is not None,
               "client_kind": self.client_kind, "last_error": self.last_error,
               "pending": [c for c in self.cfg["changes"] if c["status"] == "pending"],
               "history": [c for c in self.cfg["changes"] if c["status"] != "pending"][-30:][::-1],
               "actions": {k: {"title": a.title, "risk": a.risk, "params": a.params,
                               "required": list(a.required)} for k, a in ACTIONS.items()},
               "reads": READS}
        return out

    # ---------------------------------------------------------------- кластер
    def set_nodes(self, nodes: list[dict]) -> list[dict]:
        clean = []
        for n in nodes:
            item = {"mac": norm_mac(n["mac"]), "name": str(n.get("name") or "").strip()[:40],
                    "role": str(n.get("role") or "").strip()[:40], "ip": check_ip(n["ip"]) if n.get("ip") else ""}
            clean.append(item)
        with self.lock:
            self.cfg["nodes"] = clean
            self._save()
        return clean

    def cluster(self) -> dict:
        """Узлы кластера против того, что видит роутер: онлайн ли, совпадает ли резервирование."""
        nodes = self.cfg["nodes"]
        clients = {norm_mac(d["macaddr"]): d for d in self.read("clients") if MAC_RE.match(d.get("macaddr", ""))}
        resv = {norm_mac(r["macaddr"]): r for r in self.read("reservations") if MAC_RE.match(r.get("macaddr", ""))}
        rows, todo = [], []
        for n in nodes:
            c, r = clients.get(n["mac"]), resv.get(n["mac"])
            row = {**n, "online": bool(c), "current_ip": (c or {}).get("ipaddr", ""),
                   "link": (c or {}).get("type", ""), "reserved_ip": (r or {}).get("ipaddr", "")}
            if n["ip"] and row["reserved_ip"] != n["ip"]:
                act = "reservation_update" if r else "reservation_add"
                p = {"mac": n["mac"], "ip": n["ip"], "comment": n["name"]}
                todo.append({"action": act, "params": p})
                row["needs"] = act
            rows.append(row)
        unknown = [{"mac": m, "ip": d.get("ipaddr"), "hostname": d.get("hostname"), "type": d.get("type")}
                   for m, d in clients.items() if m not in {n["mac"] for n in nodes}]
        return {"nodes": rows, "todo": todo, "unknown_clients": unknown}

    # ---------------------------------------------------------------- изменения
    def _validate(self, action: str, params: dict) -> tuple[Action, dict]:
        a = ACTIONS.get(action)
        if not a:
            raise ValueError(f"нет действия {action!r}; список — router_actions")
        params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        missing = [k for k in a.required if k not in params]
        if missing:
            raise ValueError(f"{action}: не хватает {', '.join(missing)}")
        unknown = [k for k in params if k not in a.params]
        if unknown:
            raise ValueError(f"{action}: лишние параметры {', '.join(unknown)}")
        for k in ("mac", "new_mac"):
            if k in params:
                params[k] = norm_mac(params[k])
        if "ip" in params:
            params["ip"] = check_ip(params["ip"])
        for k in ("enable",):
            if k in params:
                params[k] = as_bool(params[k])
        return a, params

    def submit(self, action: str, params: dict, by: str, reason: str = "", human: bool = False,
               strict: bool = False) -> dict:
        """Человек из приложения выполняет сразу; ИИ — ставит в очередь на подтверждение
        (при политике auto_low действия низкого риска выполняются и для локального ИИ).
        strict — облачный ИИ: всегда только с подтверждением, политика не действует."""
        a, params = self._validate(action, params)
        ch = {"id": secrets.token_hex(4), "action": action, "title": a.title, "risk": a.risk, "params": params,
              "reason": str(reason or "")[:600], "by": by, "created": int(time.time()), "status": "pending"}
        with self.lock:
            self.cfg["changes"].append(ch)
            self.cfg["changes"] = self.cfg["changes"][-300:]
            self._save()
        if human or (not strict and self.cfg["policy"] == "auto_low" and a.risk == "low"):
            return self.decide(ch["id"], True, by="user" if human else "policy:auto_low")
        self._publish(ch)
        return ch

    def decide(self, cid: str, approve: bool, by: str = "user") -> dict:
        with self.lock:
            ch = next((c for c in self.cfg["changes"] if c["id"] == cid), None)
            if not ch:
                raise KeyError(f"нет изменения {cid}")
            if ch["status"] != "pending":
                raise ValueError(f"изменение уже {ch['status']}")
            ch["decided_by"], ch["decided"] = by, int(time.time())
            if not approve:
                ch["status"] = "rejected"
            else:
                a = ACTIONS[ch["action"]]
                try:
                    # Свежее чтение заодно проверяет сессию: сама запись идёт без повтора.
                    before = self.read(a.snapshot or "firmware", fresh=True)
                    if a.snapshot:
                        ch["before"] = before
                    ch["result"] = plain(self._run(lambda c: self._apply(c, ch["action"], ch["params"]),
                                                   retry=False))
                    ch["status"] = "done"
                except Exception as e:  # noqa: BLE001
                    ch["status"], ch["error"] = "failed", str(e)[:400]
                self.cache.clear()
            self._save()
        self._log(ch)
        self._publish(ch)
        return ch

    @staticmethod
    def _apply(c, action: str, p: dict):
        if action == "reservation_add":
            return c.add_ipv4_reservation(p["mac"], p["ip"], p.get("comment", ""), p.get("enable", True))
        if action == "reservation_update":
            return c.update_ipv4_reservation(p["mac"], macaddr=p.get("new_mac"), ipaddr=p.get("ip"),
                                             comment=p.get("comment"), enable=p.get("enable"))
        if action == "reservation_delete":
            return c.delete_ipv4_reservation(p["mac"])
        if action == "port_forward_add":
            return c.add_ipv4_port_forward(p["name"], p["external_port"], p["internal_port"], p["ip"],
                                           str(p.get("protocol", "TCP")).upper(), p.get("enable", True))
        if action == "port_forward_update":
            return c.update_ipv4_port_forward(p["name"], new_name=p.get("new_name"),
                                              external_port=p.get("external_port"),
                                              internal_port=p.get("internal_port"), ipaddr=p.get("ip"),
                                              protocol=p.get("protocol"), enable=p.get("enable"))
        if action == "port_forward_delete":
            return c.delete_ipv4_port_forward(p["name"])
        if action == "block_device":
            return c.block_device(p["mac"], p.get("name", ""))
        if action == "unblock_device":
            return c.unblock_device(p["mac"])
        if action == "wifi_set":
            from tplinkrouterc6u import Connection
            return c.set_wifi(Connection(p["band"]), enable=p["enable"])
        if action == "dhcp_server":
            return c.set_ipv4_dhcps(p["enable"])
        if action == "vpn_server":
            from tplinkrouterc6u import VPN
            if p["vpn"] not in VPN.__members__:
                raise ValueError(f"vpn: {', '.join(VPN.__members__)}")
            return c.set_vpn(VPN[p["vpn"]], p["enable"])
        if action == "device_isolation":
            return c.set_device_isolation(p["enable"])
        if action == "reboot":
            return c.reboot()
        if action == "raw_write":
            path = str(p["path"]).lstrip("/")
            if not re.match(r"^[\w/\-]+(\?form=[\w\-]+)?$", path):
                raise ValueError("path вида admin/network?form=lan_ipv4")
            data = p["data"] if isinstance(p["data"], str) else urlencode(p["data"])
            return c.request(path, data)
        raise ValueError(action)

    def changes(self, status: str = "") -> list[dict]:
        return [c for c in self.cfg["changes"] if not status or c["status"] == status][-50:][::-1]

    def _log(self, ch: dict) -> None:
        with self.log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps({k: v for k, v in ch.items() if k != "before"}, ensure_ascii=False) + "\n")

    def _publish(self, ch: dict) -> None:
        if self.bus is not None:
            self.bus.publish("router", {"type": "router_change", "change": ch})
