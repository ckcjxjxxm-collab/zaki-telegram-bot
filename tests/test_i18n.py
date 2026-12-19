"""اختبار تغطية الترجمة: كل نص عربي في واجهات الويب لازم يكون له مقابل إنجليزي.

    python3 -m tests.test_i18n

القاموس الواحد هو web/i18n.js (بيتحمّل في التطبيق المصغّر ولوحة الأدمن).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

AR = re.compile(r"[\u0600-\u06FF]")
DICT_FILE = ROOT / "web" / "i18n.js"


def ok(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(f"فشل: {label}")
    print(f"  ✅ {label}")


def load_dict() -> dict:
    text = DICT_FILE.read_text()
    match = re.search(r"var DICT = (\{.*?\});\s*\n", text, re.S)
    if not match:
        raise AssertionError("مش لاقي قاموس DICT في web/i18n.js")
    return json.loads(match.group(1))


def html_strings(path: Path) -> list[str]:
    source = path.read_text()
    source = re.sub(r"<script.*?</script>", "", source, flags=re.S)
    source = re.sub(r"<!--.*?-->", "", source, flags=re.S)
    out: list[str] = []
    for match in re.finditer(r">([^<>]+)<", source):
        value = match.group(1).strip()
        if value and AR.search(value):
            out.append(value)
    for match in re.finditer(r'(placeholder|aria-label|title|alt)="([^"]*)"', source):
        value = match.group(2).strip()
        if value and AR.search(value):
            out.append(value)
    return out


def js_strings(path: Path) -> list[str]:
    source = path.read_text()
    out: list[str] = []
    for match in re.finditer(r'"([^"\n]*)"|\'([^\'\n]*)\'|`([^`]*)`', source):
        value = (match.group(1) or match.group(2) or match.group(3) or "").strip()
        if value and AR.search(value) and "${" not in value:
            out.append(value)
    return out


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def main() -> None:
    dictionary = {norm(key): value for key, value in load_dict().items()}
    print(f"▶ قاموس الترجمة ({len(dictionary)} مدخل)")

    missing: list[str] = []
    for rel in (
        "mini/index.html",
        "mini/app.js",
        "mini/premium.js",
        "admin_ui/index.html",
        "admin_ui/app.js",
    ):
        path = ROOT / rel
        if not path.exists():
            continue
        strings = html_strings(path) if path.suffix == ".html" else js_strings(path)
        for value in strings:
            if norm(value) not in dictionary:
                missing.append(f"{rel}: {value[:70]}")
    ok(not missing, "كل نص في التطبيق المصغّر ولوحة الأدمن له ترجمة")
    if missing:
        print("\nناقص:")
        for item in missing[:40]:
            print(" -", item)

    # نصوص جاية من السيرفر وبتتعرض في التطبيق (أوضاع، مكتبة برومبتات، أسماء العمليات)
    from bot import accounts, prompts

    server_strings: list[str] = []
    for info in prompts.MODES.values():
        server_strings.append(info["label"])
        if info.get("hint"):
            server_strings.append(info["hint"])
    for item in prompts.PROMPT_LIBRARY:
        server_strings.append(item["title"])
    server_strings.extend(accounts.ACTION_NAMES.values())
    missing_server = [value for value in server_strings if AR.search(value) and norm(value) not in dictionary]
    ok(not missing_server, "كل نص جاي من السيرفر للتطبيق له ترجمة")
    if missing_server:
        print("\nناقص من السيرفر:", missing_server[:10])

    arabic_values = [key for key, value in dictionary.items() if AR.search(str(value))]
    ok(not arabic_values, "مفيش قيمة إنجليزية فيها حروف عربية")
    if arabic_values:
        print(arabic_values[:5])

    ok(all(str(value).strip() for value in dictionary.values()), "مفيش ترجمة فاضية")
    print("\nاختبار تغطية الترجمة نجح ✅")


if __name__ == "__main__":
    main()
