"""اختبارات دوال التوليد (بدون أي مكتبات خارجية).

    python3 -m tests.test_builders
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot import builders  # noqa: E402


def ok(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(f"فشل: {label}")
    print(f"  ✅ {label}")


def test_extract() -> None:
    text = 'كلام\n```html\n<div>hi</div>\n```\nوكمان\n```python\nprint(1)\n```'
    blocks = builders.extract_code_blocks(text)
    ok(len(blocks) == 2, "استخراج بلوكين كود")
    ok(blocks[0] == ("html", "<div>hi</div>"), "المحتوى واللغة صح")
    ok(blocks[1][0] == "python", "اللغة التانية صح")


def test_miniapp_separate_blocks() -> None:
    text = (
        "اتفضل:\n```html\n<html>\n<head><title>آلة</title></head>\n<body><button id=\"b\">اضغط</button></body>\n</html>\n```\n"
        "```css\nbutton { color: red; }\n```\n"
        "```js\ndocument.getElementById('b').onclick = () => alert('أهلا');\n```\n"
    )
    html_doc, error = builders.build_miniapp(text)
    ok(error == "", "مفيش خطأ")
    ok(html_doc.startswith("<!DOCTYPE html>"), "اتضاف DOCTYPE")
    ok('charset="utf-8"' in html_doc, "اتضاف charset")
    ok("button { color: red; }" in html_doc and "<style>" in html_doc, "الـ CSS اتدخل")
    ok("getElementById('b').onclick" in html_doc and "<script>" in html_doc, "الـ JS اتدخل")
    ok(html_doc.lower().index("<style>") < html_doc.lower().index("</head>"), "الـ style جوه head")


def test_miniapp_single_block() -> None:
    text = '```html\n<!DOCTYPE html>\n<html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>body{}</style></head><body>سليم</body></html>\n```'
    html_doc, error = builders.build_miniapp(text)
    ok(error == "", "بلوك واحد كامل مقبول")
    ok("سليم" in html_doc, "المحتوى موجود")


def test_miniapp_script_guard() -> None:
    text = '```html\n<html><head></head><body>ok</body></html>\n```\n```js\nconst s = "</script><img onerror=x>";\n```'
    html_doc, error = builders.build_miniapp(text)
    ok(error == "", "نجح")
    ok("</script><img" not in html_doc, "إغلاق script جوه الـ JS اتأمّن")
    ok("<\\/script>" in html_doc, "الإغلاق اتحول لصيغة آمنة")


def test_miniapp_error() -> None:
    doc, error = builders.build_miniapp("معلش مش هقدر أكتب كود دلوقتي.")
    ok(doc == "" and error != "", "رد من غير HTML بيرجع خطأ واضح")


def test_files() -> None:
    name, content, error = builders.build_file(
        "تمام\nFILE: report.md\n```markdown\n# تقرير\n- نقطة\n```"
    )
    ok(error == "" and name == "report.md", "اسم الملف من سطر FILE")
    ok(content.startswith("# تقرير") and content.endswith("\n"), "المحتوى كامل")

    name, _, error = builders.build_file("```json\n{\"a\": 1}\n```")
    ok(name == "file.json", "امتداد من لغة البلوك")

    name, _, _ = builders.build_file("FILE: ../../etc/passwd.md\n```md\nx\n```")
    ok("/" not in name and ".." not in name, "مفيش مسارات في اسم الملف")

    name, _, _ = builders.build_file("FILE: evil.exe\n```\nMZ\n```")
    ok(name.endswith(".txt"), "امتداد غير مسموح بيستبدل")

    name, doc, error = builders.build_file("مفيش كود خالص")
    ok(name == "" and doc == "" and error != "", "ملف فاضي بيترفض")


def test_bot() -> None:
    code, error = builders.build_bot("```python\nimport os\nprint(os.getenv('BOT_TOKEN'))\n```")
    ok(error == "" and "os.getenv" in code, "كود البوت اتسلم")
    _, error = builders.build_bot("نص عادي بدون كود")
    ok(error != "", "رد بدون كود بيرجع خطأ")


def test_split_and_slug() -> None:
    text = ("سطر قصير\n" * 1000).strip()
    parts = builders.split_long(text, limit=3800)
    ok(all(len(p) <= 3800 for p in parts), "كل جزء أقل من الحد")
    ok("".join(p.replace("\n", "") for p in parts) == text.replace("\n", ""), "مفيش نص ضايع")

    ok(builders.slugify("حاسبة الضرايب 2026!") == "حاسبة-الضرايب-2026", "slug عربي سليم")
    ok("/" not in builders.unique_dir_name("app", "a/b") and ".." not in builders.unique_dir_name("app", ".."), "اسم مجلد آمن")


def main() -> None:
    for func in (
        test_extract,
        test_miniapp_separate_blocks,
        test_miniapp_single_block,
        test_miniapp_script_guard,
        test_miniapp_error,
        test_files,
        test_bot,
        test_split_and_slug,
    ):
        print(f"▶ {func.__name__}")
        func()
    print("\nكل اختبارات المولّدات نجحت ✅")


if __name__ == "__main__":
    main()
