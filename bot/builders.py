"""تحويل رد الموديل إلى ملفات جاهزة: ميني أب / بوت / ملف عام.

كل الدوال هنا نقية (بدون شبكة أو قاعدة بيانات) وقابلة للاختبار مباشرة.
"""

from __future__ import annotations

import re
import secrets

_FENCE = re.compile(r"```([A-Za-z0-9_+-]*)[ \t]*\n?(.*?)```", re.S)

_EXT_BY_LANG = {
    "python": "py",
    "py": "py",
    "javascript": "js",
    "js": "js",
    "json": "json",
    "html": "html",
    "css": "css",
    "markdown": "md",
    "md": "md",
    "csv": "csv",
    "sql": "sql",
    "bash": "sh",
    "sh": "sh",
    "yaml": "yaml",
    "yml": "yml",
    "xml": "xml",
    "ts": "ts",
    "typescript": "ts",
    "text": "txt",
    "txt": "txt",
}

_ALLOWED_NAME = re.compile(r"^[A-Za-z0-9_\u0600-\u06FF][A-Za-z0-9_.\-\u0600-\u06FF]{0,60}$")
_ALLOWED_EXT = {"py", "js", "json", "html", "css", "md", "csv", "sql", "sh", "yaml", "yml", "xml", "ts", "txt"}


def extract_code_blocks(text: str) -> list[tuple[str, str]]:
    """يرجع [(اللغة, الكود), ...] من كل بلوكات الماركداون."""
    return [
        (match.group(1).strip().lower(), match.group(2).strip("\n"))
        for match in _FENCE.finditer(text or "")
    ]


def _looks_like_html(code: str) -> bool:
    low = code.lower()
    return "<html" in low or "<!doctype html" in low or "<body" in low


def _inline_css(html_doc: str, css: str) -> str:
    if not css.strip():
        return html_doc
    style = f"<style>\n{css.strip()}\n</style>"
    if "</head>" in html_doc.lower():
        return re.sub(r"</head>", lambda _: style + "\n</head>", html_doc, count=1, flags=re.I)
    return style + "\n" + html_doc


def _inline_js(html_doc: str, js: str) -> str:
    if not js.strip():
        return html_doc
    safe_js = js.strip().replace("</script", "<\\/script")
    script = f"<script>\n{safe_js}\n</script>"
    if "</body>" in html_doc.lower():
        return re.sub(r"</body>", lambda _: script + "\n</body>", html_doc, count=1, flags=re.I)
    return html_doc + "\n" + script


def _normalize_html(html_doc: str) -> str:
    doc = html_doc.strip()
    low = doc.lower()
    if "<html" in low and "<!doctype" not in low:
        doc = "<!DOCTYPE html>\n" + doc
        low = doc.lower()
    if "<head" in low and "charset" not in low:
        doc = re.sub(r"(<head[^>]*>)", r'\1\n<meta charset="utf-8">', doc, count=1, flags=re.I)
    return doc


def build_miniapp(ai_text: str) -> tuple[str, str]:
    """يرجع (html كامل, رسالة خطأ). واحد بس منهم بيكون فاضي."""
    blocks = extract_code_blocks(ai_text)

    html = next(
        (
            code
            for lang, code in blocks
            if lang in ("html", "htm") or _looks_like_html(code)
        ),
        None,
    )
    if html is None:
        match = re.search(r"(<!DOCTYPE html.*?</html>)", ai_text or "", re.S | re.I)
        if match:
            html = match.group(1)
    if html is None:
        return "", "الموديل مرجعش صفحة HTML كاملة. جرّب وصف أوضح."

    css = "\n".join(code for lang, code in blocks if lang == "css")
    js = "\n".join(code for lang, code in blocks if lang in ("js", "javascript"))

    html = _inline_css(html, css)
    html = _inline_js(html, js)
    return _normalize_html(html), ""


def _clean_filename(name: str, fallback: str) -> str:
    name = name.strip().strip("`\"'").replace("\\", "/").split("/")[-1]
    if not name or name in (".", ".."):
        name = fallback
    if not _ALLOWED_NAME.match(name):
        name = fallback
    stem, _, ext = name.rpartition(".")
    if not stem:
        stem, ext = name, ""
    ext = ext.lower()
    if ext not in _ALLOWED_EXT:
        ext = fallback.rpartition(".")[2]
        name = f"{stem}.{ext}"
    return name[:64]


def build_file(ai_text: str, fallback_name: str = "file.txt") -> tuple[str, str, str]:
    """يرجع (اسم الملف, المحتوى, خطأ)."""
    text = ai_text or ""
    blocks = extract_code_blocks(text)

    name_match = re.search(
        r"^\s*(?:#|//|<!--)?\s*FILE:\s*([^\s>]+)\s*(?:-->)?\s*$",
        text,
        re.M,
    )
    name = name_match.group(1) if name_match else ""

    content = None
    ext_from_lang = ""
    for lang, code in blocks:
        if lang in ("python", "py") and fallback_name.endswith(".py"):
            content, ext_from_lang = code, "py"
            break
    if content is None and blocks:
        lang, code = blocks[0]
        content = code
        ext_from_lang = _EXT_BY_LANG.get(lang, "")

    if content is None:
        if "import " in text or "def " in text:
            content = text
        else:
            return "", "", "الموديل مرجعش محتوى ملف. جرّب وصف أوضح."

    if not name:
        ext = ext_from_lang or fallback_name.rpartition(".")[2] or "txt"
        stem = fallback_name.rpartition(".")[0] or "file"
        name = f"{stem}.{ext}"

    cleaned = _clean_filename(name, fallback_name)
    return cleaned, content.strip("\n") + "\n", ""


def build_bot(ai_text: str) -> tuple[str, str]:
    """يرجع (كود bot.py, خطأ)."""
    name, content, error = build_file(ai_text, fallback_name="bot.py")
    if error:
        return "", error
    if not name.endswith(".py"):
        name = name.rpartition(".")[0] + ".py" if "." in name else name + ".py"
    return content, ""


def split_long(text: str, limit: int = 3800) -> list[str]:
    """يقسّم نص طويل على حدود الأسطر لرسائل تيليجرام."""
    parts: list[str] = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip("\n")
    if text:
        parts.append(text)
    return parts or [""]


def slugify(text: str, fallback: str = "app") -> str:
    slug = re.sub(r"[^\w\u0600-\u06FF]+", "-", (text or "").strip().lower())
    slug = re.sub(r"-{2,}", "-", slug).strip("-_")
    slug = slug[:32].strip("-_")
    return slug or fallback


def unique_dir_name(kind: str, title: str) -> str:
    return f"{kind}-{slugify(title)}-{secrets.token_hex(3)}"
