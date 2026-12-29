#!/usr/bin/env python3
"""今月の宿題を出す。台帳の next(次に見る月)が今月か過ぎているものを並べる。

  python scripts/homework.py            # 今月
  python scripts/homework.py 2027-07    # その月に出る宿題を先に見る
"""
import datetime
import sys

from db import load_sources


def due(sources, month):
    return [s for s in sources.values() if s["who"] == "claude" and s["next"] <= month]


if __name__ == "__main__":
    month = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().strftime("%Y-%m")
    rows = due(load_sources(), month)
    print(f"{month} の宿題: {len(rows)} 件")
    for s in rows:
        print(f"\n[{s['id']}] {s['name']}({s['publisher']})\n  手元: {s['as_of']}  {s['url']}\n  探し方: {s['find']}")
