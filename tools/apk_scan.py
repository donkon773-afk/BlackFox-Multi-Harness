"""Статический обзор APK приложения управления роутером (TP-Link Tether и подобных).

Ничего не запускает и не меняет: читает classes*.dex и ресурсы как zip и выписывает строки,
похожие на адреса веб-API роутера, локальные протоколы и облачные эндпоинты. Итог — report.md
рядом с APK: из него видно, какие формы API (admin/...?form=...) приложение использует и
что ещё стоит перенести в hub/router.py.

    python -I tools/apk_scan.py <папка с base.apk и split_*.apk>
"""
from __future__ import annotations

import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

PATTERNS = {
    "luci_forms": re.compile(rb"(?:admin|login|locale|domain_login)/[a-z0-9_]+\?form=[a-z0-9_]+", re.I),
    "luci_paths": re.compile(rb"cgi-bin/[a-z0-9_/;=.]+", re.I),
    "tmp_tdp": re.compile(rb"\b(?:TMP|TDP|tmpd|tdpd|tdp_|tmp_)[A-Za-z0-9_]{2,40}"),
    "app_api": re.compile(rb"/(?:api|app|v\d)/[A-Za-z0-9_/\-]{3,60}"),
    "cloud": re.compile(rb"[a-z0-9.\-]+\.(?:tplinkcloud|tp-link|tplinknbu|tplinkdns|i\.tplinknbu)\.(?:com|net|cn)[A-Za-z0-9/_\-.]*", re.I),
    "ports": re.compile(rb"\b(?:20001|20002|20003|29810|1040|5353)\b"),
    "crypto": re.compile(rb"\b(?:RSA/ECB/[A-Za-z0-9]+|AES/(?:CBC|GCM|ECB)/[A-Za-z0-9]+|HmacSHA256|PKCS1|OAEP[A-Za-z0-9]*)"),
    "methods": re.compile(rb"\b(?:operation=(?:read|write|load|insert|remove|update)|method\":\"(?:get|set|do)[A-Za-z]*)"),
}


def scan(folder: Path) -> str:
    hits: dict[str, Counter] = defaultdict(Counter)
    apks = sorted(folder.glob("*.apk"))
    if not apks:
        raise SystemExit(f"в {folder} нет .apk")
    for apk in apks:
        with zipfile.ZipFile(apk) as z:
            for info in z.infolist():
                name = info.filename
                if not (name.endswith(".dex") or name.startswith(("assets/", "res/raw/")) or name.endswith(".json")):
                    continue
                if info.file_size > 60_000_000:
                    continue
                data = z.read(info)
                for key, rx in PATTERNS.items():
                    for m in rx.findall(data):
                        hits[key][m.decode("latin-1")] += 1
    out = [f"# Обзор APK: {folder.name}", "", "Файлы: " + ", ".join(a.name for a in apks), ""]
    titles = {"luci_forms": "Формы веб-API LuCI (то же, что у веб-интерфейса роутера)",
              "luci_paths": "Пути cgi-bin", "tmp_tdp": "Локальные протоколы TMP/TDP",
              "app_api": "Пути REST-API", "cloud": "Облачные адреса TP-Link", "ports": "Номера портов",
              "crypto": "Криптография", "methods": "Операции и методы"}
    for key, title in titles.items():
        c = hits.get(key)
        out += [f"## {title} ({len(c or {})})", ""]
        for s, n in sorted((c or {}).items(), key=lambda x: (-x[1], x[0]))[:300]:
            out.append(f"- `{s}` ×{n}")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    d = Path(sys.argv[1]).resolve()
    rep = scan(d)
    (d / "report.md").write_text(rep, "utf-8")
    print(f"отчёт: {d / 'report.md'}")
