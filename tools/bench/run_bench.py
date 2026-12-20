"""Стенд замеров LLM-движков: llama-server (CUDA/Vulkan/CPU/RPC) и Ollama.

Для каждого прогона: запуск сервера -> время загрузки (до /health) -> проба -> замер pp/tg
-> сэмплирование CPU/RAM/VRAM/GPU. Результаты дописываются в results/results.jsonl
(повторный запуск пропускает уже выполненные job-ы).

Только stdlib + ctypes (Windows). Запуск:  python run_bench.py [--only подстрока] [--list]
"""
import argparse, ctypes, ctypes.wintypes as wt, json, os, re, statistics, subprocess, sys, threading, time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LL = os.path.join(HERE, "llama.cpp")
RES = os.path.join(HERE, "results")
LOGS = os.path.join(RES, "logs")
JSONL = os.path.join(RES, "results.jsonl")
RPC_ADDR = "192.168.0.93:50052"   # GTX 1060 6 ГБ (DESKTOP-GFRF7U7)
LIZA = "192.168.0.84:50052"        # GTX 1650 Ti 4 ГБ (Liza, i7-10870H, 16 ГБ RAM)
BOTH = RPC_ADDR + "," + LIZA       # порядок задаёт индексы: RPC0 = 1060, RPC1 = 1650 Ti
PORT = 8190
NCPU = os.cpu_count() or 12

M = r"H:\LMStudio\models"
MODELS = {
    "qwen3-0.6b Q8_0": M + r"\Qwen\Qwen3-0.6B-GGUF\Qwen3-0.6B-Q8_0.gguf",
    "qwen3-4b Q4_K_M": r"C:\Users\Admin\.ollama\models\blobs\sha256-3e4cb14174460404e7a233e531675303b2fbf7749c02f91864fe311ab6344e4f",
    "gpt-oss-20b MXFP4": M + r"\HauhauCS\GPT-OSS-20B-Uncensored-HauhauCS-Aggressive\GPT-OSS-20B-Uncensored-HauhauCS-MXFP4-Aggressive.gguf",
    "gpt-oss-20b IQ4_NL": M + r"\DavidAU\OpenAi-GPT-oss-20b-abliterated-uncensored-NEO-Imatrix-gguf\OpenAI-20B-NEOPlus-Uncensored-IQ4_NL.gguf",
    "qwen4-35b-a3b Q8_0 (strata)": M + r"\SC117\Qwen4-35B-A3B-abliterated-Strata\Qwen4-35B-A3B-PLE-Q8_0.gguf",
    "qwen4-35b-a3b IQ4_XS": M + r"\AtomicChat\Qwen4-35B-A3B-Uncensored-GGUF\Qwen4-35B-A3B-Uncensored-AD-IQ4_XS.gguf",
}
ENGINES = {  # имя: (папка сборки, доп. аргументы)
    "llama.cpp CUDA12 (3060)": ("cuda12", ["--device", "CUDA0"]),
    "llama.cpp CUDA12 ngl0 (GPU только помогает)": ("cuda12", ["--device", "CUDA0", "-ngl", "0"]),
    "llama.cpp Vulkan (3060)": ("vulkan", ["--device", "Vulkan0"]),
    "llama.cpp CPU": ("cpu", ["--device", "none"]),
    "RPC: только 2-й ПК": ("cuda12_rpc11", ["--rpc", RPC_ADDR, "--device", "RPC0"]),
    "RPC: 3060 + 2-й ПК": ("cuda12_rpc11", ["--rpc", RPC_ADDR, "--device", "CUDA0,RPC0"]),
    # --- три машины: 3060 (локально) + GTX 1060 6 ГБ (.93) + GTX 1650 Ti 4 ГБ "Liza" (.84) ---
    "3M: только 1650 Ti (Liza)": ("cuda12_rpc11", ["--rpc", LIZA, "--device", "RPC0"]),
    "3M: 3060 + 1650 Ti": ("cuda12_rpc11", ["--rpc", LIZA, "--device", "CUDA0,RPC0"]),
    "3M: 1060 + 1650 Ti (без 3060)": ("cuda12_rpc11", ["--rpc", BOTH, "--device", "RPC0,RPC1"]),
    "3M: 3060 + 1060 + 1650 Ti (layer)": ("cuda12_rpc11", ["--rpc", BOTH, "--device", "CUDA0,RPC0,RPC1"]),
    "3M Vulkan-клиент: 3060 + 1060 + 1650 Ti": ("vulkan_rpc11", ["--rpc", BOTH, "--device", "Vulkan0,RPC0,RPC1"]),
    "3M tensor-split (-sm tensor)": ("cuda12_rpc11", ["--rpc", BOTH, "--device", "CUDA0,RPC0,RPC1", "-sm", "tensor"]),
    "3M ручной -ts 12,6,4": ("cuda12_rpc11", ["--rpc", BOTH, "--device", "CUDA0,RPC0,RPC1", "-ts", "12,6,4", "-ngl", "99"]),
}
PLAN = [  # (модель, [движки])
    ("qwen3-0.6b Q8_0", [e for e in ENGINES if not e.startswith("3M")]),
    ("qwen3-4b Q4_K_M", [e for e in ENGINES if not e.startswith("3M")]),
    ("gpt-oss-20b MXFP4", ["llama.cpp CUDA12 (3060)", "llama.cpp Vulkan (3060)", "llama.cpp CPU",
                           "RPC: только 2-й ПК", "RPC: 3060 + 2-й ПК"]),
    ("gpt-oss-20b IQ4_NL", ["llama.cpp CUDA12 (3060)", "llama.cpp Vulkan (3060)", "RPC: 3060 + 2-й ПК",
                            "llama.cpp CPU", "RPC: только 2-й ПК"]),
    ("qwen4-35b-a3b Q8_0 (strata)", ["llama.cpp CUDA12 (3060)", "llama.cpp Vulkan (3060)", "llama.cpp CPU",
                                     "RPC: 3060 + 2-й ПК"]),
    ("qwen4-35b-a3b IQ4_XS", ["llama.cpp CUDA12 (3060)", "RPC: 3060 + 2-й ПК", "llama.cpp Vulkan (3060)"]),
    # ---- три машины ----
    ("qwen3-0.6b Q8_0", ["3M: только 1650 Ti (Liza)", "3M: 3060 + 1650 Ti", "3M: 3060 + 1060 + 1650 Ti (layer)"]),
    ("qwen3-4b Q4_K_M", ["3M: только 1650 Ti (Liza)", "3M: 3060 + 1650 Ti", "3M: 1060 + 1650 Ti (без 3060)",
                         "3M: 3060 + 1060 + 1650 Ti (layer)", "3M Vulkan-клиент: 3060 + 1060 + 1650 Ti",
                         "3M tensor-split (-sm tensor)", "3M ручной -ts 12,6,4"]),
    ("gpt-oss-20b MXFP4", ["3M: 3060 + 1650 Ti", "3M: 1060 + 1650 Ti (без 3060)", "3M: 3060 + 1060 + 1650 Ti (layer)",
                           "3M Vulkan-клиент: 3060 + 1060 + 1650 Ti", "3M tensor-split (-sm tensor)", "3M ручной -ts 12,6,4"]),
    ("gpt-oss-20b IQ4_NL", ["3M: 3060 + 1650 Ti", "3M: 1060 + 1650 Ti (без 3060)", "3M: 3060 + 1060 + 1650 Ti (layer)",
                            "3M Vulkan-клиент: 3060 + 1060 + 1650 Ti"]),
    ("qwen4-35b-a3b IQ4_XS", ["3M: 3060 + 1650 Ti", "3M: 3060 + 1060 + 1650 Ti (layer)"]),
]
# Ollama: qwen3:4b есть в библиотеке, остальные импортируются из GGUF во временный тег и удаляются после замера
OLLAMA_MODELS = ["qwen3-4b Q4_K_M", "qwen3-0.6b Q8_0", "gpt-oss-20b MXFP4", "gpt-oss-20b IQ4_NL"]

PROMPT_BASE = ("Распределённые вычисления позволяют разбить крупную модель на части и запускать их на разных "
               "устройствах. Узлы обмениваются активациями по сети, а скорость генерации зависит от пропускной "
               "способности, задержек и объёма доступной видеопамяти. ")
PROMPT = PROMPT_BASE * 8 + "\nКратко объясни, как это работает, и перечисли основные ограничения:"

# ---------------------------------------------------------------- системные метрики (ctypes)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)


class MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD)] + [
        (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                       "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                       "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                                       "PrivateUsage")]


def ft(f):
    return (f.dwHighDateTime << 32) | f.dwLowDateTime


def sys_times():
    i, k, u = wt.FILETIME(), wt.FILETIME(), wt.FILETIME()
    k32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u))
    return ft(i), ft(k) + ft(u)  # (idle, total)


def mem_status():
    m = MEMSTAT(); m.dwLength = ctypes.sizeof(m)
    k32.GlobalMemoryStatusEx(ctypes.byref(m))
    return (m.ullTotalPhys - m.ullAvailPhys) / 2**30, (m.ullTotalPageFile - m.ullAvailPageFile) / 2**30


def open_proc(pid):
    return k32.OpenProcess(0x0410 | 0x1000, False, pid)


def proc_mem(h):
    c = PMC(); c.cb = ctypes.sizeof(c)
    if not psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb):
        return 0.0, 0.0
    return c.WorkingSetSize / 2**30, c.PrivateUsage / 2**30


def proc_cpu_time(h):
    c, e, k, u = wt.FILETIME(), wt.FILETIME(), wt.FILETIME(), wt.FILETIME()
    if not k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
        return 0
    return ft(k) + ft(u)


class Sampler:
    """Сэмплирует систему, процесс сервера и GPU (через persistent nvidia-smi) каждые ~0.5 с."""

    def __init__(self):
        self.rows, self.phase, self.pid, self._stop = [], "idle", None, False
        self.gpu = {"util": 0.0, "vram": 0.0, "power": 0.0}
        self.smi = subprocess.Popen(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,power.draw",
             "--format=csv,noheader,nounits", "-lms", "500"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, creationflags=0x08000000)
        threading.Thread(target=self._read_smi, daemon=True).start()
        self.t = threading.Thread(target=self._loop, daemon=True)
        self.t.start()

    def _read_smi(self):
        for line in self.smi.stdout:
            try:
                u, v, p = [float(x) for x in line.split(",")]
                self.gpu = {"util": u, "vram": v / 1024, "power": p}
            except ValueError:
                pass

    def _loop(self):
        pi, pt = sys_times(); h = None; last_pid = None; pc = None; tw = time.time()
        while not self._stop:
            time.sleep(0.5)
            i, t = sys_times()
            cpu = 100.0 * (1 - (i - pi) / max(1, t - pt)); pi, pt = i, t
            ram, commit = mem_status()
            ws = priv = pcpu = 0.0
            if self.pid:
                if self.pid != last_pid:
                    if h: k32.CloseHandle(h)
                    h = open_proc(self.pid); last_pid = self.pid; pc = proc_cpu_time(h); tw = time.time()
                if h:
                    ws, priv = proc_mem(h)
                    now = time.time(); c = proc_cpu_time(h)
                    pcpu = 100.0 * ((c - pc) / 1e7) / max(1e-6, (now - tw)) / NCPU
                    pc, tw = c, now
            self.rows.append(dict(t=time.time(), ph=self.phase, cpu=cpu, ram=ram, commit=commit, ws=ws,
                                  priv=priv, pcpu=pcpu, **{"g_" + k: v for k, v in self.gpu.items()}))

    def stop(self):
        self._stop = True
        self.smi.kill()

    def summary(self, phase):
        r = [x for x in self.rows if x["ph"] == phase]
        if not r:
            return {}
        f = lambda k: [x[k] for x in r]
        return dict(sys_cpu_avg=round(statistics.mean(f("cpu")), 1), sys_cpu_max=round(max(f("cpu")), 1),
                    srv_cpu_avg=round(statistics.mean(f("pcpu")), 1),
                    ram_used_max_gb=round(max(f("ram")), 2), commit_max_gb=round(max(f("commit")), 2),
                    srv_ws_max_gb=round(max(f("ws")), 2), srv_priv_max_gb=round(max(f("priv")), 2),
                    gpu_util_avg=round(statistics.mean(f("g_util")), 1), gpu_util_max=round(max(f("g_util")), 1),
                    vram_used_max_gb=round(max(f("g_vram")), 2), gpu_power_avg_w=round(statistics.mean(f("g_power")), 1))


# ---------------------------------------------------------------- http
def http(url, data=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def kill_tree(pid):
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)


def parse_log(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    out = {}
    # последний блок "layer N assigned to device X" (fit может переназначать слои — берём финальный проход)
    blocks = re.split(r"(?=load_tensors: layer\s+0 assigned)", txt)
    if len(blocks) > 1:
        cnt = {}
        for dev in re.findall(r"load_tensors: layer\s+\d+ assigned to device (\S+?),", blocks[-1]):
            cnt[dev] = cnt.get(dev, 0) + 1
        if cnt:
            out["layers_by_device"] = cnt
            out["offloaded_layers"] = "+".join(f"{d}:{n}" for d, n in cnt.items())
    bufs = {}
    for dev, kind, mib in re.findall(r"(\S+) (model|KV|compute) buffer size\s*=\s*([\d.]+) MiB", txt):
        bufs.setdefault(dev, {})
        bufs[dev][kind] = bufs[dev].get(kind, 0) + float(mib)
    if bufs: out["buffers_mib"] = {d: {k: round(v) for k, v in b.items()} for d, b in bufs.items()}
    return out


def tail(path, n=6):
    try:
        return open(path, encoding="utf-8", errors="replace").read().strip().splitlines()[-n:]
    except OSError:
        return []


# ---------------------------------------------------------------- job: llama-server
def run_llama(model, engine, load_timeout=1500, req_timeout=900):
    folder, extra = ENGINES[engine]
    exe = os.path.join(LL, folder, "llama-server.exe")
    safe = re.sub(r"[^\w.-]+", "_", f"{model}__{engine}")
    log = os.path.join(LOGS, safe + ".log")
    rec = dict(model=model, engine=engine, exe=folder, model_file=os.path.basename(MODELS[model]),
               size_gb=round(os.path.getsize(MODELS[model]) / 2**30, 2), time=time.strftime("%F %T"))
    # предпроверка RPC-серверов: ждём до 2 минут (после крэша они сами перезапускаются), меряем RTT TCP
    import socket
    if "--rpc" in extra:
        for addr in extra[extra.index("--rpc") + 1].split(","):
            h, pt = addr.split(":"); rtts = []; t_wait = time.time()
            while time.time() - t_wait < 120:
                try:
                    for _ in range(8):
                        t1 = time.perf_counter(); c = socket.create_connection((h, int(pt)), timeout=2); c.close()
                        rtts.append((time.perf_counter() - t1) * 1000); time.sleep(0.05)
                    break
                except OSError:
                    rtts = []; time.sleep(5)
            if not rtts:
                rec["status"] = "rpc_down"; rec["error"] = f"{addr} недоступен"; return rec
            rec.setdefault("rpc_rtt_ms", {})[addr] = round(statistics.median(rtts), 2)
    s = Sampler(); time.sleep(1.5)
    base = {"vram": s.gpu["vram"], "ram": mem_status()[0]}
    rec["baseline"] = {"vram_gb": round(base["vram"], 2), "ram_used_gb": round(base["ram"], 2)}
    cmd = [exe, "-m", MODELS[model], "--host", "127.0.0.1", "--port", str(PORT), "-c", "4096", "-np", "1",
           "--no-webui", "-lv", "5", *extra]
    rec["cmd"] = " ".join(cmd[1:])
    lf = open(log, "w", encoding="utf-8")
    p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, creationflags=0x08000000, cwd=os.path.dirname(exe))
    s.pid = p.pid; s.phase = "load"; t0 = time.time(); ok = False
    try:
        while time.time() - t0 < load_timeout:
            if p.poll() is not None:
                rec["status"] = "crash"; rec["exit"] = p.returncode; break
            try:
                if http(f"http://127.0.0.1:{PORT}/health", timeout=2).get("status") == "ok":
                    ok = True; break
            except Exception:
                pass
            time.sleep(0.5)
        else:
            rec["status"] = "load_timeout"
        rec["load_s"] = round(time.time() - t0, 1)
        s.phase = "settle"; time.sleep(1.0)
        if ok:
            rec["status"] = "ok"
            s.phase = "probe"
            pr = http(f"http://127.0.0.1:{PORT}/completion", dict(prompt=PROMPT, n_predict=16, temperature=0,
                      cache_prompt=False, ignore_eos=True), timeout=req_timeout)["timings"]
            rate = max(0.05, pr["predicted_per_second"])
            n = int(min(128, max(24, rate * 30)))
            runs = []
            for k in range(1 if rate < 3 else 2):
                s.phase = "gen" if k == 0 else "gen2"
                r = http(f"http://127.0.0.1:{PORT}/completion", dict(prompt=PROMPT, n_predict=n, temperature=0,
                         cache_prompt=False, ignore_eos=True), timeout=req_timeout)["timings"]
                runs.append(dict(pp_tokens=r["prompt_n"], pp_tps=round(r["prompt_per_second"], 2),
                                 tg_tokens=r["predicted_n"], tg_tps=round(r["predicted_per_second"], 2)))
            rec["runs"] = runs
            rec["pp_tps"] = round(statistics.mean(x["pp_tps"] for x in runs), 2)
            rec["tg_tps"] = round(statistics.mean(x["tg_tps"] for x in runs), 2)
            rec["pp_tokens"] = runs[0]["pp_tokens"]
    except Exception as e:  # noqa
        rec["status"] = "error"; rec["error"] = repr(e)[:300]
    finally:
        s.phase = "idle"
        kill_tree(p.pid); p.wait(); lf.close(); s.stop(); time.sleep(2)
    rec["load_res"] = s.summary("load")
    gen = s.summary("gen")
    if gen: rec["gen_res"] = gen
    rec.update(parse_log(log))
    if rec["status"] != "ok":
        rec["log_tail"] = tail(log)
    return rec


# ---------------------------------------------------------------- job: Ollama
def run_ollama(label="qwen3-4b Q4_K_M"):
    imported = label != "qwen3-4b Q4_K_M"  # у Ollama есть только qwen3:4b, остальное импортируем из GGUF во временный тег
    tag = "bench-" + re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") if imported else "qwen3:4b"
    rec = dict(model=label, engine="Ollama (CUDA)", exe="ollama", time=time.strftime("%F %T"),
               model_file=tag, size_gb=round(os.path.getsize(MODELS[label]) / 2**30, 2))
    if imported:
        mf = os.path.join(RES, f"{tag}.Modelfile")
        open(mf, "w", encoding="utf-8").write(f'FROM {MODELS[label]}\n')
        c = subprocess.run(["ollama", "create", tag, "-f", mf], capture_output=True, text=True, timeout=1800)
        if c.returncode != 0:
            rec["status"] = "crash"; rec["log_tail"] = (c.stdout + c.stderr).strip().splitlines()[-4:]
            return rec
    subprocess.run(["ollama", "stop", tag], capture_output=True); time.sleep(2)
    s = Sampler(); time.sleep(1.5)
    rec["baseline"] = {"vram_gb": round(s.gpu["vram"], 2), "ram_used_gb": round(mem_status()[0], 2)}
    try:
        s.phase = "load"; t0 = time.time()
        http("http://127.0.0.1:11434/api/generate", dict(model=tag, prompt="", keep_alive="5m"), timeout=600)
        rec["load_s"] = round(time.time() - t0, 1)
        s.phase = "probe"
        runs = []
        for k in range(3):
            s.phase = "gen" if k == 1 else ("gen2" if k == 2 else "probe")
            # уникальный префикс, иначе Ollama переиспользует KV-кэш и pp получается завышенным
            r = http("http://127.0.0.1:11434/api/generate", dict(model=tag, prompt=f"[{k}-{time.time_ns()}] " + PROMPT, stream=False, keep_alive="5m",
                     options=dict(num_predict=128, temperature=0, num_ctx=4096)), timeout=900)
            if k == 0: continue
            runs.append(dict(pp_tokens=r["prompt_eval_count"], pp_tps=round(r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9), 2),
                             tg_tokens=r["eval_count"], tg_tps=round(r["eval_count"] / (r["eval_duration"] / 1e9), 2)))
        ps = subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout
        rec["ollama_ps"] = ps.strip().splitlines()[-1] if ps.strip() else ""
        rec["runs"] = runs; rec["status"] = "ok"
        rec["pp_tps"] = round(statistics.mean(x["pp_tps"] for x in runs), 2)
        rec["tg_tps"] = round(statistics.mean(x["tg_tps"] for x in runs), 2)
        rec["pp_tokens"] = runs[0]["pp_tokens"]
    except Exception as e:  # noqa
        rec["status"] = "error"; rec["error"] = repr(e)[:300]
    finally:
        s.phase = "idle"; s.stop()
        subprocess.run(["ollama", "stop", tag], capture_output=True)
        if imported:  # удаляем только созданный мной временный тег
            subprocess.run(["ollama", "rm", tag], capture_output=True)
    rec["load_res"] = s.summary("load"); g = s.summary("gen")
    if g: rec["gen_res"] = g
    return rec


# ---------------------------------------------------------------- job: LM Studio (его собственный рантайм llama.cpp)
LMS = os.path.expandvars(r"%USERPROFILE%\.lmstudio\bin\lms.exe")
LMS_KEYS = {
    "qwen3-0.6b Q8_0": "qwen3-0.6b",
    "gpt-oss-20b MXFP4": "gpt-oss-20b-uncensored-hauhaucs-aggressive",
    "gpt-oss-20b IQ4_NL": "openai-gpt-oss-20b-abliterated-uncensored-neo-imatrix",
    "qwen4-35b-a3b Q8_0 (strata)": "qwen4-35b-a3b-abliterated-strata",
    "qwen4-35b-a3b IQ4_XS": "qwen4-35b-a3b-uncensored",
}
LMS_JOBS = [("qwen3-0.6b Q8_0", "LM Studio CUDA13 gpu=max", "max"), ("qwen3-0.6b Q8_0", "LM Studio CUDA13 gpu=off", "off"),
            ("gpt-oss-20b MXFP4", "LM Studio CUDA13 auto", None), ("gpt-oss-20b IQ4_NL", "LM Studio CUDA13 auto", None),
            ("qwen4-35b-a3b Q8_0 (strata)", "LM Studio CUDA13 auto", None),
            ("qwen4-35b-a3b IQ4_XS", "LM Studio CUDA13 auto", None)]


def run_lms(model, engine, gpu, load_timeout=1500):
    key = LMS_KEYS[model]; ident = "bench-tmp"
    rec = dict(model=model, engine=engine, exe="lmstudio", model_file=key, time=time.strftime("%F %T"),
               size_gb=round(os.path.getsize(MODELS[model]) / 2**30, 2))
    subprocess.run([LMS, "unload", ident], capture_output=True)
    s = Sampler(); time.sleep(1.5)
    rec["baseline"] = {"vram_gb": round(s.gpu["vram"], 2), "ram_used_gb": round(mem_status()[0], 2)}
    cmd = [LMS, "load", key, "--identifier", ident, "-c", "4096", "-y"] + (["--gpu", gpu] if gpu else [])
    rec["cmd"] = " ".join(cmd[1:])
    try:
        s.phase = "load"; t0 = time.time()
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=load_timeout)
        rec["load_s"] = round(time.time() - t0, 1)
        if r.returncode != 0:
            rec["status"] = "crash"; rec["log_tail"] = (r.stdout + r.stderr).strip().splitlines()[-6:]
        else:
            runs = []
            for k in range(3):
                s.phase = "gen" if k == 1 else ("gen2" if k == 2 else "probe")
                d = http("http://127.0.0.1:1234/api/v0/completions", dict(model=ident, prompt=f"[{k}-{time.time_ns()}] " + PROMPT,
                         max_tokens=128, temperature=0, stream=False), timeout=1200)
                if k == 0: continue
                st, us = d.get("stats", {}), d.get("usage", {})
                ttft = st.get("time_to_first_token") or 0
                runs.append(dict(pp_tokens=us.get("prompt_tokens"), pp_tps=round(us["prompt_tokens"] / ttft, 2) if ttft else None,
                                 tg_tokens=us.get("completion_tokens"), tg_tps=round(st.get("tokens_per_second", 0), 2)))
            rec["runs"] = runs; rec["status"] = "ok"
            rec["pp_tps"] = round(statistics.mean(x["pp_tps"] for x in runs if x["pp_tps"]), 2)
            rec["tg_tps"] = round(statistics.mean(x["tg_tps"] for x in runs), 2)
            rec["pp_tokens"] = runs[0]["pp_tokens"]
            rec["lms_ps"] = subprocess.run([LMS, "ps"], capture_output=True, text=True).stdout.strip()[-300:]
    except Exception as e:  # noqa
        rec["status"] = "error"; rec["error"] = repr(e)[:300]
    finally:
        s.phase = "idle"; s.stop()
        subprocess.run([LMS, "unload", ident], capture_output=True)
    rec["load_res"] = s.summary("load"); g = s.summary("gen")
    if g: rec["gen_res"] = g
    return rec


def done_keys():
    if not os.path.exists(JSONL): return set()
    return {(r["model"], r["engine"]) for r in map(json.loads, open(JSONL, encoding="utf-8")) if r.get("status") != "crash_retry"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=""); ap.add_argument("--list", action="store_true")
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()
    os.makedirs(LOGS, exist_ok=True)
    jobs = [(m, e) for m, es in PLAN for e in es] + [(m, "Ollama (CUDA)") for m in OLLAMA_MODELS] + [(m, e) for m, e, _ in LMS_JOBS]
    jobs = list(dict.fromkeys(jobs))  # убрать дубли, сохранив порядок
    jobs = [j for j in jobs if a.only.lower() in f"{j[0]} {j[1]}".lower()]
    if not a.redo:
        d = done_keys(); jobs = [j for j in jobs if j not in d]
    if a.list:
        for j in jobs: print(j)
        return
    for i, (m, e) in enumerate(jobs, 1):
        print(f"[{i}/{len(jobs)}] {m} | {e}", flush=True)
        if e.startswith("Ollama"): rec = run_ollama(m)
        elif e.startswith("LM Studio"): rec = run_lms(m, e, next(g for mm, ee, g in LMS_JOBS if (mm, ee) == (m, e)))
        else: rec = run_llama(m, e)
        with open(JSONL, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"   -> {rec['status']} load={rec.get('load_s')}s pp={rec.get('pp_tps')} tg={rec.get('tg_tps')} "
              f"layers={rec.get('offloaded_layers')}", flush=True)


if __name__ == "__main__":
    main()
