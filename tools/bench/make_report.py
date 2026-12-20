"""Собирает results.jsonl в REPORT.md и results.csv (для каждой пары модель+движок берётся последняя запись)."""
import csv, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
rows = {}
for line in open(os.path.join(RES, "results.jsonl"), encoding="utf-8"):
    r = json.loads(line)
    rows[(r["model"], r["engine"])] = r  # последняя запись выигрывает

model_order = []
for r in rows.values():
    if r["model"] not in model_order:
        model_order.append(r["model"])


def g(r, sect, key, nd=1, default="–"):
    v = (r.get(sect) or {}).get(key)
    return default if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def status(r):
    return {"ok": "ok", "crash": "✗ крэш", "load_timeout": "✗ таймаут", "error": "✗ ошибка"}.get(r["status"], r["status"])


head = ["Движок", "Слои", "Загрузка, с", "pp, t/s", "tg, t/s", "CPU сист. %", "CPU проц. %", "RAM макс, ГБ",
        "RAM проц., ГБ", "VRAM макс, ГБ", "GPU util %", "GPU Вт"]
md = ["# Сравнение движков и распараллеливания LLM (RTX 3060 12 ГБ + 2-й ПК 6 ГБ по RPC)\n",
      "pp = обработка промпта (~600 токенов), tg = генерация (128 токенов). CPU/RAM/VRAM — за фазу генерации; "
      "VRAM/RAM — абсолютные значения по системе (включая фон: ~2.3 ГБ VRAM и ~29 ГБ RAM заняты до теста).\n"]
csv_rows = [["model", "engine", "status", "layers", "load_s", "pp_tps", "tg_tps", "sys_cpu_avg", "srv_cpu_avg", "ram_used_max_gb",
             "srv_ws_max_gb", "vram_used_max_gb", "gpu_util_avg", "gpu_power_avg_w", "size_gb"]]
for m in model_order:
    sz = next(r for r in rows.values() if r["model"] == m).get("size_gb")
    md.append(f"\n## {m} ({sz} ГБ)\n")
    md.append("| " + " | ".join(head) + " |")
    md.append("|" + "|".join(["---"] * len(head)) + "|")
    mr = [r for r in rows.values() if r["model"] == m]
    best = max((r.get("tg_tps") or 0 for r in mr), default=0)
    for r in mr:
        if r["status"] != "ok":
            why = (r.get("log_tail") or [r.get("error", "")])[-1][-90:]
            md.append(f"| {r['engine']} | {status(r)} | – | – | – | – | – | – | – | – | – | – |")
            csv_rows.append([m, r["engine"], r["status"]] + [""] * 12)
            continue
        tg = f"**{r['tg_tps']}**" if r["tg_tps"] == best else str(r["tg_tps"])
        gr, lr = r.get("gen_res") or {}, r.get("load_res") or {}
        md.append("| " + " | ".join([r["engine"], r.get("offloaded_layers") or ("100% GPU" if "100% GPU" in r.get("ollama_ps", "") else "–"),
                                      str(r.get("load_s")), str(r.get("pp_tps")), tg, g(r, "gen_res", "sys_cpu_avg"),
                                      g(r, "gen_res", "srv_cpu_avg"), g(r, "gen_res", "ram_used_max_gb", 1),
                                      g(r, "gen_res", "srv_ws_max_gb", 1), g(r, "gen_res", "vram_used_max_gb", 1),
                                      g(r, "gen_res", "gpu_util_avg", 0), g(r, "gen_res", "gpu_power_avg_w", 0)]) + " |")
        csv_rows.append([m, r["engine"], r["status"], r.get("offloaded_layers", ""), r.get("load_s"), r.get("pp_tps"), r.get("tg_tps"),
                         gr.get("sys_cpu_avg"), gr.get("srv_cpu_avg"), gr.get("ram_used_max_gb"), gr.get("srv_ws_max_gb"),
                         gr.get("vram_used_max_gb"), gr.get("gpu_util_avg"), gr.get("gpu_power_avg_w"), r.get("size_gb")])

open(os.path.join(RES, "REPORT.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
with open(os.path.join(RES, "results.csv"), "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f).writerows(csv_rows)
print(f"{len(rows)} записей -> REPORT.md, results.csv")
