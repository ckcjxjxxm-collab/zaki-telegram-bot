"""قراءة الملفات والصور وملفات APK/ZIP بدون تنفيذ أي حاجة (stdlib بشكل أساسي)."""

from __future__ import annotations

import base64
import io
import zipfile

TEXT_EXTENSIONS = {
    "txt", "md", "markdown", "json", "py", "js", "ts", "jsx", "tsx", "css", "html", "htm",
    "xml", "csv", "tsv", "yml", "yaml", "ini", "cfg", "conf", "log", "sh", "bat", "sql",
    "java", "kt", "kts", "c", "h", "cpp", "cs", "go", "rs", "php", "rb", "env", "toml",
    "gradle", "properties", "srt", "vtt",
}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif", "bmp"}
IMAGE_MIME_EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
    "image/bmp": "bmp",
    "image/x-ms-bmp": "bmp",
}
TEXT_MIME_PREFIXES = ("text/",)
TEXT_MIME_EXACT = {
    "application/json", "application/xml", "application/x-yaml", "application/yaml",
    "application/javascript", "application/x-sh", "application/x-python-code",
}
IMAGE_MIME_PREFIX = "image/"

MAX_TEXT_CHARS = 15000


def file_extension(filename: str) -> str:
    name = (filename or "").lower().rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[-1] if "." in name else ""


def image_mime(data: bytes) -> str | None:
    """يكتشف نوع الصورة من البايتات نفسها (مش من اسم الملف). يرجع MIME أو None."""
    if not data:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"BM"):
        return "image/bmp"
    return None


def image_data_url(data: bytes, mime: str | None = None) -> str:
    """يحوّل الصورة لـ data URL يتبعت للموديل البصري."""
    mime = mime or image_mime(data) or "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def kind_for(filename: str, mime: str = "") -> str:
    """يرجع: image | pdf | apk | zip | text | unsupported"""
    ext = file_extension(filename)
    mime = (mime or "").lower()

    if mime.startswith(IMAGE_MIME_PREFIX) or ext in IMAGE_EXTENSIONS:
        return "image"
    if ext == "pdf" or mime == "application/pdf":
        return "pdf"
    if ext in ("apk", "xapk") or mime in (
        "application/vnd.android.package-archive",
        "application/java-archive",
    ):
        return "apk"
    if ext == "zip" or mime in ("application/zip", "application/x-zip-compressed"):
        return "zip"
    if ext in TEXT_EXTENSIONS or mime.startswith(TEXT_MIME_PREFIXES) or mime in TEXT_MIME_EXACT:
        return "text"
    return "unsupported"


def decode_text(data: bytes, limit: int = MAX_TEXT_CHARS) -> str:
    if not data:
        return ""
    sample = data[: limit * 4]
    for encoding in ("utf-8-sig", "utf-8", "utf-16"):
        try:
            text = sample.decode(encoding)
            return text[:limit]
        except (UnicodeDecodeError, UnicodeError):
            continue
    return sample.decode("utf-8", errors="replace")[:limit]


def _human_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def summarize_zip(data: bytes, limit_entries: int = 30) -> dict:
    """ملخص محتوى ZIP/APK من غير فك ضغط فعلي (قراءة الفهرس فقط)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        return {"kind": "zip", "text": "", "note": "الملف مش ZIP صالح أو تالف."}

    infos = archive.infolist()
    names = [info.filename for info in infos]
    total_size = sum(info.file_size for info in infos)

    lines = [
        f"عدد الملفات: {len(infos)}",
        f"الحجم بعد الفك: {_human_size(total_size)}",
    ]

    abis = sorted({name.split("/")[1] for name in names if name.startswith("lib/") and name.count("/") >= 2})
    if abis:
        lines.append("المعماريات (ABIs): " + ", ".join(abis))
    dex_count = sum(1 for name in names if name.startswith("classes") and name.endswith(".dex"))
    if dex_count:
        lines.append(f"ملفات DEX: {dex_count}")
    marker = [n for n in ("AndroidManifest.xml", "META-INF/MANIFEST.MF", "resources.arsc") if n in names]
    if marker:
        lines.append("ملفات مميزة: " + ", ".join(marker))
    asset_count = sum(1 for name in names if name.startswith("assets/") and not name.endswith("/"))
    if asset_count:
        lines.append(f"ملفات assets: {asset_count}")
    sig_files = [name for name in names if name.startswith("META-INF/") and name.upper().endswith((".RSA", ".DSA", ".EC"))]
    if sig_files:
        lines.append("توقيعات: " + ", ".join(sig_files[:5]))

    largest = sorted(infos, key=lambda info: info.file_size, reverse=True)[:8]
    lines.append("أكبر الملفات:")
    for info in largest:
        lines.append(f"- {info.filename} ({_human_size(info.file_size)})")

    shown = [name for name in names if not name.endswith("/")][:limit_entries]
    lines.append(f"أول {len(shown)} ملف:")
    lines.extend(f"- {name}" for name in shown)
    if len(names) > limit_entries:
        lines.append(f"... وفيه {len(names) - limit_entries} ملف تاني.")

    return {"kind": "zip", "text": "\n".join(lines), "note": ""}


def pdf_text(data: bytes, limit: int = MAX_TEXT_CHARS) -> dict:
    try:
        from pypdf import PdfReader  # استيراد متأخر عشان يبقى اختياري
    except Exception:
        return {
            "kind": "pdf",
            "text": "",
            "note": "قراءة PDF محتاجة المكتبة pypdf — ثبّتها: pip install pypdf",
        }
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = len(reader.pages)
        chunks = []
        for page in reader.pages[:20]:
            chunks.append(page.extract_text() or "")
            if sum(len(c) for c in chunks) > limit:
                break
        text = "\n".join(chunks).strip()[:limit]
        if not text:
            return {"kind": "pdf", "text": "", "note": f"PDF فيه {pages} صفحة لكن مفيش نص قابل للاستخراج (ممكن يكون صور)."}
        return {"kind": "pdf", "text": text, "note": f"عدد الصفحات: {pages}"}
    except Exception:
        return {"kind": "pdf", "text": "", "note": "تعذر قراءة ملف PDF ده."}


def file_summary(data: bytes, filename: str, mime: str = "") -> dict:
    """يرجع {"kind", "text", "note"}."""
    kind = kind_for(filename, mime)

    if kind == "apk":
        result = summarize_zip(data)
        result["kind"] = "apk"
        result["note"] = "ملخص ثابت (static) لملف APK — من غير تشغيل أو فك تنفيذ."
        return result
    if kind == "zip":
        return summarize_zip(data)
    if kind == "pdf":
        return pdf_text(data)
    if kind == "text":
        text = decode_text(data)
        if not text.strip():
            return {"kind": "text", "text": "", "note": "الملف فاضي."}
        return {"kind": "text", "text": text, "note": ""}
    if kind == "image":
        return {"kind": "image", "text": "", "note": "image"}
    return {"kind": "unsupported", "text": "", "note": "نوع الملف ده مش مدعوم للقراءة."}
