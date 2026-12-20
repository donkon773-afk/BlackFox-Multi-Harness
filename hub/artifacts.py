"""Артефакты разных нейросетей: автоизвлечение из ответов, разбор тегов, поиск нативных артефактов на ПК."""
from __future__ import annotations

import base64
import difflib
import mimetypes
import os
import re
from pathlib import Path
from typing import Any

MAX_TEXT_BYTES = 1_500_000
MAX_IMAGE_BYTES = 5_000_000

# Поддерживаемые типы артефактов
ARTIFACT_KINDS = ("code", "html", "svg", "markdown", "mermaid", "json", "diff", "plan", "image", "file")

EXT_TO_LANG = {
    ".py": "python", ".js": "javascript", ".mjs": "javascript", ".ts": "typescript", ".tsx": "tsx",
    ".jsx": "jsx", ".html": "html", ".htm": "html", ".css": "css", ".scss": "scss", ".svg": "svg",
    ".json": "json", ".md": "markdown", ".markdown": "markdown", ".mmd": "mermaid", ".mermaid": "mermaid",
    ".diff": "diff", ".patch": "diff", ".sh": "bash", ".ps1": "powershell", ".sql": "sql",
    ".java": "java", ".kt": "kotlin", ".rs": "rust", ".go": "go", ".c": "c", ".cpp": "cpp",
    ".h": "c", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".xml": "xml", ".txt": "text",
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
TEXT_EXTS = set(EXT_TO_LANG.keys())

# Блоки кода ```lang[:title] ... ``` и теги <artifact ...> / <antArtifact ...>
_TAG_RE = re.compile(
    r"<(?:ant)?[Aa]rtifact\b([^>]*)>(.*?)</(?:ant)?[Aa]rtifact>",
    re.DOTALL,
)
_ATTR_RE = re.compile(r'(\w+)\s*=\s*"([^"]*)"')
_FENCE_RE = re.compile(
    r"```([A-Za-z0-9_+#.-]*)(?:[ \t]+([^\r\n]+))?\r?\n(.*?)```",
    re.DOTALL,
)
_FILE_HEADER_RE = re.compile(r"^\s*(?://|#|<!--|/\*)\s*([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]{1,8})\s*(?:-->|\*/)?\s*$")


def detect_kind(language: str = "", content: str = "", file_path: str = "", explicit_kind: str = "") -> tuple[str, str]:
    """Определяет (kind, normalized_language) для артефакта."""
    lang = (language or "").strip().lower()
    if lang.startswith("."):
        lang = EXT_TO_LANG.get(lang, lang.lstrip("."))
    ext = Path(file_path).suffix.lower() if file_path else ""
    if not lang and ext:
        lang = EXT_TO_LANG.get(ext, "")

    if explicit_kind in ARTIFACT_KINDS:
        return explicit_kind, lang or explicit_kind

    if ext in IMAGE_EXTS:
        return "image", ext.lstrip(".")

    trimmed = (content or "").lstrip()
    low = trimmed[:400].lower()

    if lang in ("svg",) or (low.startswith("<svg") and "</svg>" in content.lower()):
        return "svg", "svg"
    if lang in ("html", "htm") or low.startswith("<!doctype html") or low.startswith("<html"):
        return "html", "html"
    if lang in ("mermaid", "mmd") or re.match(
        r"^(?:flowchart|graph|sequenceDiagram|stateDiagram|classDiagram|erDiagram|gantt|pie|mindmap)\b",
        trimmed,
    ):
        return "mermaid", "mermaid"
    if lang in ("diff", "patch") or (trimmed.startswith("diff --git ") or (trimmed.startswith("--- ") and "\n+++ " in trimmed[:300])):
        return "diff", "diff"
    if lang == "json" or (trimmed.startswith(("{", "[")) and trimmed.rstrip().endswith(("}", "]")) and len(trimmed) > 2):
        if lang == "json":
            return "json", "json"
    if lang in ("md", "markdown"):
        if file_path and any(k in Path(file_path).name.lower() for k in ("plan", "task", "roadmap", "walkthrough")):
            return "plan", "markdown"
        return "markdown", "markdown"
    if lang:
        return "code", lang
    if file_path:
        return "file", ext.lstrip(".")
    return "markdown", "markdown"


def _guess_title(kind: str, lang: str, content: str, hint: str = "", index: int = 1) -> str:
    if hint:
        cleaned = re.sub(r'^(?:title|file|filename)\s*[:=]\s*', "", hint.strip(), flags=re.I).strip('"\' ')
        if cleaned:
            return cleaned[:100]
    first_lines = [ln.strip() for ln in content.splitlines()[:5] if ln.strip()]
    if first_lines:
        m = _FILE_HEADER_RE.match(first_lines[0])
        if m:
            return Path(m.group(1)).name
        if kind == "html":
            tm = re.search(r"<title[^>]*>(.*?)</title>", content, re.I | re.S)
            if tm and tm.group(1).strip():
                return re.sub(r"\s+", " ", tm.group(1).strip())[:90]
        if kind in ("markdown", "plan"):
            hm = re.match(r"^#{1,3}\s+(.+)", first_lines[0])
            if hm:
                return hm.group(1).strip()[:90]
        if kind == "code":
            dm = re.search(r"^(?:def|class|function|async function|export (?:default )?(?:function|class)|struct|interface)\s+([A-Za-z_][A-Za-z0-9_]*)", first_lines[0])
            if dm:
                return f"{dm.group(1)}.{lang}" if lang else dm.group(1)
    names = {
        "html": "Веб-превью",
        "svg": "Векторная графика",
        "mermaid": "Диаграмма",
        "json": "JSON-данные",
        "diff": "Патч / Diff",
        "plan": "План",
        "markdown": "Документ",
        "code": f"Код ({lang})" if lang else "Фрагмент кода",
    }
    base = names.get(kind, "Артефакт")
    return f"{base} #{index}" if index > 1 else base


def extract_artifacts(text: str, *, min_code_lines: int = 8) -> list[dict[str, Any]]:
    """Извлекает артефакты из ответа нейросети (теги <artifact>/<antArtifact> и значимые блоки кода/HTML/SVG/Mermaid)."""
    if not text or len(text) < 20:
        return []
    found: list[dict[str, Any]] = []
    seen_hashes: set[int] = set()

    # 1. Явные теги <artifact> / <antArtifact>
    for m in _TAG_RE.finditer(text):
        attrs = dict(_ATTR_RE.findall(m.group(1)))
        body = m.group(2).strip("\r\n")
        if not body.strip():
            continue
        h = hash(body)
        if h in seen_hashes:
            continue
        seen_hashes.add(h)
        raw_type = attrs.get("type", "")
        lang = attrs.get("language", "")
        explicit_kind = ""
        if "html" in raw_type:
            explicit_kind, lang = "html", "html"
        elif "svg" in raw_type:
            explicit_kind, lang = "svg", "svg"
        elif "mermaid" in raw_type:
            explicit_kind, lang = "mermaid", "mermaid"
        elif "markdown" in raw_type:
            explicit_kind, lang = "markdown", "markdown"
        elif raw_type in ARTIFACT_KINDS:
            explicit_kind = raw_type
        kind, norm_lang = detect_kind(lang, body, attrs.get("path", ""), explicit_kind)
        title = attrs.get("title") or _guess_title(kind, norm_lang, body, index=len(found) + 1)
        found.append({
            "title": title,
            "kind": kind,
            "language": norm_lang,
            "content": body,
            "file_path": attrs.get("path", ""),
            "meta": {"extracted": "tag", "lines": body.count("\n") + 1, "bytes": len(body.encode("utf-8"))},
        })

    # 2. Fenced code blocks
    cleaned_text = _TAG_RE.sub("", text)
    for m in _FENCE_RE.finditer(cleaned_text):
        raw_lang = (m.group(1) or "").strip()
        hint = (m.group(2) or "").strip()
        body = m.group(3).strip("\r\n")
        if not body.strip():
            continue
        lines = body.count("\n") + 1
        kind, norm_lang = detect_kind(raw_lang, body)
        # HTML / SVG / Mermaid / Diff извлекаем даже если они короткие (>= 3 строк), обычный код — от min_code_lines
        always_rich = kind in ("html", "svg", "mermaid", "diff")
        if not always_rich and lines < min_code_lines:
            continue
        if always_rich and lines < 2 and len(body) < 40:
            continue
        h = hash(body)
        if h in seen_hashes:
            continue
        seen_hashes.add(h)
        title = _guess_title(kind, norm_lang, body, hint=hint, index=len(found) + 1)
        found.append({
            "title": title,
            "kind": kind,
            "language": norm_lang,
            "content": body,
            "file_path": "",
            "meta": {"extracted": "fence", "lines": lines, "bytes": len(body.encode("utf-8"))},
        })

    return found


def make_diff(a_text: str, b_text: str, a_label: str = "A", b_label: str = "B") -> dict[str, Any]:
    """Строит unified diff и статистику изменений между двумя артефактами."""
    a_lines = (a_text or "").splitlines()
    b_lines = (b_text or "").splitlines()
    diff_lines = list(difflib.unified_diff(a_lines, b_lines, fromfile=a_label, tofile=b_label, lineterm=""))
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "diff": "\n".join(diff_lines),
        "added": added,
        "removed": removed,
        "identical": not diff_lines,
    }


def _safe_candidate(path: Path, agent: str, origin: str, group: str = "") -> dict[str, Any] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    if not path.is_file() or st.st_size == 0:
        return None
    ext = path.suffix.lower()
    is_img = ext in IMAGE_EXTS
    if not is_img and ext not in TEXT_EXTS:
        return None
    if is_img and st.st_size > MAX_IMAGE_BYTES:
        return None
    if not is_img and st.st_size > MAX_TEXT_BYTES:
        return None
    kind, lang = detect_kind("", "", str(path))
    if not is_img and ext in (".md", ".markdown") and origin in ("antigravity_brain", "claude_plans"):
        kind = "plan" if any(w in path.name.lower() for w in ("plan", "task", "walkthrough", "spec")) else "markdown"
    preview = ""
    if not is_img:
        try:
            preview = path.read_text("utf-8", "replace")[:260].strip()
        except OSError:
            return None
    return {
        "path": str(path),
        "name": path.name,
        "title": path.stem.replace("_", " ").replace("-", " ").strip() or path.name,
        "agent": agent,
        "origin": origin,
        "group": group,
        "kind": kind,
        "language": lang,
        "size": st.st_size,
        "mtime": st.st_mtime,
        "preview": preview,
    }


def discover_native_artifacts(workspaces: list[str] | None = None, limit: int = 80) -> list[dict[str, Any]]:
    """Находит нативные артефакты нейросетей на ПК: Antigravity brain, Claude plans, Codex/Vibe файлы и артефакты проектов."""
    home = Path.home()
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(item: dict[str, Any] | None):
        if not item:
            return
        key = os.path.normcase(os.path.abspath(item["path"]))
        if key not in seen:
            seen.add(key)
            found.append(item)

    # 1. Antigravity brain (CLI + Desktop)
    for brain_root in (home / ".gemini" / "antigravity-cli" / "brain", home / ".gemini" / "antigravity" / "brain"):
        if not brain_root.is_dir():
            continue
        try:
            convs = sorted((p for p in brain_root.iterdir() if p.is_dir() and not p.name.startswith(".")),
                           key=lambda p: p.stat().st_mtime, reverse=True)[:18]
        except OSError:
            convs = []
        for conv in convs:
            try:
                for f in conv.iterdir():
                    if f.is_file() and not f.name.startswith(".") and not f.name.endswith(".metadata.json"):
                        add(_safe_candidate(f, "antigravity", "antigravity_brain", group=conv.name[:8]))
            except OSError:
                continue

    # 2. Claude Code plans
    claude_plans = home / ".claude" / "plans"
    if claude_plans.is_dir():
        try:
            for f in sorted(claude_plans.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:25]:
                if f.is_file() and not f.name.startswith("."):
                    add(_safe_candidate(f, "claude", "claude_plans", group="plans"))
        except OSError:
            pass

    # 3. Codex attachments / automations
    for sub in ("attachments", "codex-remote-attachments"):
        d = home / ".codex" / sub
        if d.is_dir():
            try:
                for f in sorted(d.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:15]:
                    if f.is_file() and not f.name.startswith("."):
                        add(_safe_candidate(f, "codex", "codex_files", group=sub))
            except OSError:
                pass

    # 4. Mistral Vibe prompts / active artifacts
    vibe_prompts = home / ".vibe" / "prompts"
    if vibe_prompts.is_dir():
        try:
            for f in sorted(vibe_prompts.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[:15]:
                if f.is_file() and not f.name.startswith("."):
                    add(_safe_candidate(f, "mistral", "vibe_prompts", group="prompts"))
        except OSError:
            pass

    # 5. Рабочие папки: заметные артефакты (markdown-отчёты, html, svg, mermaid, diff) в корне
    for ws in (workspaces or [])[:4]:
        p = Path(ws)
        if not p.is_dir():
            continue
        try:
            for f in sorted(p.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in (".md", ".html", ".svg", ".mmd", ".diff", ".patch"):
                    add(_safe_candidate(f, "user", "workspace", group=p.name))
                    if len(found) >= limit * 2:
                        break
        except OSError:
            continue

    found.sort(key=lambda x: x["mtime"], reverse=True)
    return found[:limit]


def read_artifact_file(path_str: str) -> dict[str, Any]:
    """Безопасно читает локальный файл-артефакт (текст или изображение как data-URI)."""
    p = Path(path_str).resolve()
    if not p.is_file():
        raise ValueError("файл не найден")
    st = p.stat()
    ext = p.suffix.lower()
    mime = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
    if ext in IMAGE_EXTS:
        if st.st_size > MAX_IMAGE_BYTES:
            raise ValueError("изображение больше 5 МБ")
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        return {
            "title": p.name,
            "kind": "image",
            "language": ext.lstrip("."),
            "content": f"data:{mime};base64,{b64}",
            "file_path": str(p),
            "meta": {"mime": mime, "bytes": st.st_size},
        }
    if st.st_size > MAX_TEXT_BYTES:
        raise ValueError("файл слишком большой (максимум 1.5 МБ)")
    text = p.read_text("utf-8", "replace")
    kind, lang = detect_kind("", text, str(p))
    return {
        "title": p.name,
        "kind": kind,
        "language": lang,
        "content": text,
        "file_path": str(p),
        "meta": {"mime": mime, "bytes": st.st_size, "lines": text.count("\n") + 1},
    }
