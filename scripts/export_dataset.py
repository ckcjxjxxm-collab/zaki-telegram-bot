"""تصدير تقييمات 👍 من قاعدة البيانات إلى JSONL جاهز للـ fine-tuning.

    python3 scripts/export_dataset.py --db data/app.db --out data/finetune.jsonl --min-rating 1
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot.prompts import SYSTEM_BASE  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="تصدير داتاسِت التدريب من تقييمات البوت")
    parser.add_argument("--db", default=str(ROOT / "data" / "app.db"))
    parser.add_argument("--out", default=str(ROOT / "data" / "finetune.jsonl"))
    parser.add_argument("--min-rating", type=int, default=1, choices=[-1, 0, 1])
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        raise SystemExit(f"قاعدة البيانات مش موجودة: {db_path}")

    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT prompt, answer FROM feedback"
        " WHERE rating IS NOT NULL AND rating >= ? ORDER BY id",
        (args.min_rating,),
    ).fetchall()
    conn.close()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for prompt, answer in rows:
            record = {
                "messages": [
                    {"role": "system", "content": SYSTEM_BASE},
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": answer},
                ]
            }
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(f"تم تصدير {len(rows)} مثال إلى {out_path}")


if __name__ == "__main__":
    main()
