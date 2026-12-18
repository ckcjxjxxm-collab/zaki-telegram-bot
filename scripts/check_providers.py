"""فحص مزوّدي الذكاء الاصطناعي: بيجرب كل مزوّد لوحده وبعدها سلسلة الـfallback.

مش محتاج توكن تيليجرام ولا قاعدة بيانات — بيقرأ نفس إعدادات البوت.

    python3 scripts/check_providers.py            # جدول النتايج
    python3 scripts/check_providers.py --json     # نفس الحاجة JSON
    python3 scripts/check_providers.py --chain    # يجرّب طلب واحد عبر السلسلة كلها
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot.ai import AIError, AIPool  # noqa: E402
from bot.config import BASE_DIR  # noqa: E402
from bot.providers import load_provider_configs  # noqa: E402


def _icon(ok: bool) -> str:
    return "✅" if ok else "❌"


async def run(args: argparse.Namespace) -> int:
    providers_file = BASE_DIR / (args.providers_file or "providers.json")
    configs = load_provider_configs(providers_file, default_max_tokens=4096)
    if not configs:
        print("مفيش أي مزوّد متاح. شوف providers.json أو متغيرات البيئة.")
        return 2

    pool = AIPool(configs)
    try:
        results = await pool.self_test()
        if args.chain:
            chain_ok = True
            chain_text = ""
            try:
                chain_text = await pool.chat(
                    [{"role": "user", "content": args.chain_prompt}], max_tokens=64
                )
            except AIError as exc:
                chain_ok = False
                chain_text = str(exc)
        else:
            chain_ok = True
            chain_text = ""

        if args.json:
            print(
                json.dumps(
                    {
                        "count": len(results),
                        "keyless": sum(1 for r in results if r["keyless"]),
                        "ok": sum(1 for r in results if r["ok"]),
                        "results": results,
                        "chain": {"ok": chain_ok, "text": chain_text} if args.chain else None,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(f"مزوّدين: {len(results)} | شغالين: {sum(1 for r in results if r['ok'])}\n")
            for item in results:
                kind = "بدون مفتاح" if item["keyless"] else "بمفتاح"
                print(
                    f"{_icon(item['ok'])} {item['name']:<14} {kind:<10} "
                    f"{item['status']:<4} {item['latency_ms']:>6}ms  {item['model']}"
                )
                if item["text"]:
                    print(f"     ↳ {item['text'][:90]}")
            if args.chain:
                print(f"\nسلسلة الـfallback: {_icon(chain_ok)} {chain_text[:160]}")
        return 0 if any(r["ok"] for r in results) else 1
    finally:
        await pool.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="فحص مزوّدي الذكاء الاصطناعي")
    parser.add_argument("--json", action="store_true", help="إخراج JSON")
    parser.add_argument("--chain", action="store_true", help="جرّب طلب واحد عبر السلسلة")
    parser.add_argument(
        "--chain-prompt",
        default="قول كلمة واحدة بس: تمام",
        help="نص الطلب في وضع --chain",
    )
    parser.add_argument("--providers-file", default="", help="مسار ملف المزوّدين")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
