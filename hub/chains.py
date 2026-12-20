"""Цепочки и таймеры совместных комнат: проверка того, что прислал пользователь, и расчёт времени.

Цепочка — то, что пользователь собирает сам в редакторе комнаты:

    {"lanes": [                                   ветки идут одновременно (например, группы A и B)
        {"name": "A", "steps": [                  шаги ветки — по порядку
            {"agents": ["claude"], "text": "…"},  агент отвечает; несколько агентов в шаге — одновременно
            {"delay_min": 10},                    пауза (шаг без агентов)
            {"agents": ["codex", "mistral"], "at": "03:00", "text": ""}   ждать до времени, потом шаг
        ]}],
     "repeat": 1}                                 сколько раз пройти цепочку целиком

Таймер срабатывает в уже работающей комнате:

    {"agents": [...], "text": "…", "use_chain": false,
     "start": {"delay_min": 30} | {"at": "03:00"} | {"at": "2026-12-21T09:00"},
     "every_min": 0, "times": 0}               повтор каждые N минут; times=0 — пока не удалят
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta

MAX_LANES = 6
MAX_STEPS = 60
MAX_REPEAT = 20
MAX_DELAY_MIN = 7 * 24 * 60
MAX_TEXT = 12000
DEFAULT_INSTRUCTION = "Сделай свою часть: ответь, дополни или исправь предыдущих."

_HHMM = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def at_to_ts(at: str, now: float | None = None) -> float:
    """«03:00» — ближайшие 03:00 (сегодня или завтра); «2026-12-21T09:00» — точная дата, по местному времени ПК."""
    at = (at or "").strip()
    now = now if now is not None else time.time()
    m = _HHMM.match(at)
    if m:
        base = datetime.fromtimestamp(now)
        t = base.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        if t.timestamp() <= now:
            t += timedelta(days=1)
        return t.timestamp()
    try:
        return datetime.fromisoformat(at.replace(" ", "T")).timestamp()
    except ValueError:
        raise ValueError(f"время «{at}»: нужно ЧЧ:ММ или ГГГГ-ММ-ДДTЧЧ:ММ") from None


def _num(v, lo: float, hi: float, what: str) -> float:
    try:
        x = float(v or 0)
    except (TypeError, ValueError):
        raise ValueError(f"{what}: нужно число") from None
    if not lo <= x <= hi:
        raise ValueError(f"{what}: от {lo:g} до {hi:g}")
    return x


def _agents(raw, allowed: list[str], what: str) -> list[str]:
    out = []
    for a in raw or []:
        if a not in allowed:
            raise ValueError(f"{what}: агента «{a}» нет в составе комнаты")
        if a not in out:
            out.append(a)
    return out


def normalize_chain(spec: dict, allowed: list[str]) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("цепочка должна быть объектом")
    lanes_in = spec.get("lanes") or []
    if not lanes_in:
        raise ValueError("в цепочке нет ни одной ветки")
    if len(lanes_in) > MAX_LANES:
        raise ValueError(f"веток не больше {MAX_LANES}")
    lanes, total = [], 0
    for i, lane in enumerate(lanes_in):
        name = (str(lane.get("name") or "").strip() or chr(ord("A") + i))[:40]
        steps = []
        for j, st in enumerate(lane.get("steps") or []):
            where = f"ветка {name}, шаг {j + 1}"
            agents = _agents(st.get("agents"), allowed, where)
            step = {"agents": agents, "text": str(st.get("text") or "")[:MAX_TEXT]}
            if st.get("delay_min"):
                step["delay_min"] = _num(st["delay_min"], 0, MAX_DELAY_MIN, f"{where}: пауза, мин")
            if st.get("at"):
                at_to_ts(st["at"])  # проверка формата
                step["at"] = str(st["at"]).strip()
            if not agents and not step.get("delay_min") and not step.get("at"):
                continue  # пустой шаг — молча убираем
            steps.append(step)
        if not steps:
            raise ValueError(f"в ветке {name} нет шагов")
        total += len(steps)
        lanes.append({"name": name, "steps": steps})
    if total > MAX_STEPS:
        raise ValueError(f"шагов всего не больше {MAX_STEPS}")
    return {"lanes": lanes, "repeat": int(_num(spec.get("repeat") or 1, 1, MAX_REPEAT, "повторов"))}


def chain_agents(spec: dict) -> list[str]:
    out: list[str] = []
    for lane in spec.get("lanes", []):
        for st in lane.get("steps", []):
            out += [a for a in st.get("agents", []) if a not in out]
    return out


def normalize_timer(spec: dict, allowed: list[str], has_chain: bool) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("таймер должен быть объектом")
    use_chain = bool(spec.get("use_chain"))
    agents = _agents(spec.get("agents"), allowed, "таймер")
    if use_chain and not has_chain:
        raise ValueError("у комнаты нет цепочки: сначала соберите её в редакторе")
    if not use_chain and not agents:
        raise ValueError("таймеру нужен хотя бы один агент или цепочка комнаты")
    start = spec.get("start") or {}
    out = {"agents": agents, "text": str(spec.get("text") or "")[:MAX_TEXT], "use_chain": use_chain,
           "every_min": _num(spec.get("every_min"), 0, MAX_DELAY_MIN, "повтор, мин"),
           "times": int(_num(spec.get("times"), 0, 10000, "сколько раз"))}
    if out["every_min"] and out["every_min"] < 1:
        raise ValueError("повтор не чаще раза в минуту")
    if start.get("at"):
        at_to_ts(start["at"])
        out["start"] = {"at": str(start["at"]).strip()}
    else:
        out["start"] = {"delay_min": _num(start.get("delay_min"), 0, MAX_DELAY_MIN, "через, мин")}
    return out


def first_fire(spec: dict, now: float | None = None) -> float:
    now = now if now is not None else time.time()
    st = spec["start"]
    return at_to_ts(st["at"], now) if st.get("at") else now + float(st.get("delay_min") or 0) * 60


def next_fire(spec: dict, prev_due: float, runs_done: int, now: float | None = None) -> float | None:
    """Следующее срабатывание после runs_done запусков, или None — таймер исчерпан."""
    now = now if now is not None else time.time()
    every = float(spec.get("every_min") or 0) * 60
    times = int(spec.get("times") or 0)
    if not every or (times and runs_done >= times):
        return None
    nxt = prev_due + every
    while nxt <= now:  # хаб был выключен: пропущенные срабатывания не догоняем пачкой
        nxt += every
    return nxt


def describe_timer(spec: dict) -> str:
    who = "цепочка комнаты" if spec.get("use_chain") else ", ".join(spec.get("agents") or [])
    st = spec.get("start") or {}
    when = f"в {st['at']}" if st.get("at") else f"через {st.get('delay_min', 0):g} мин"
    rep = ""
    if spec.get("every_min"):
        rep = f", затем каждые {spec['every_min']:g} мин" + (f" ({spec['times']} раз)" if spec.get("times") else "")
    return f"{who} — {when}{rep}"
