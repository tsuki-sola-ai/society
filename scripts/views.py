#!/usr/bin/env python3
"""ページが見られた回数を GoatCounter から取り、data/views.json に保存する。1日1回、AIは使わない。
見る人のブラウザーが GoatCounter を止めていても、サイトの中のファイルを読むだけなので数字が出る。
1つでも取れなければ何も書かず、前の数字と時点を残す。
計測のタグ(count.js)があるページを自分で探すので、ページを足したときの作業はない。"""
import datetime
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "views.json"
SITE = "/society"
COUNTER = "https://tsuki-sola.goatcounter.com/counter/"
TAG = "gc.zgo.at/count.js"


def paths(root=ROOT):
    """計測しているページ。GoatCounter は末尾のスラッシュを外して記録する"""
    found = [p.parent.relative_to(root).as_posix() for p in root.rglob("index.html") if TAG in p.read_text(encoding="utf-8")]
    return sorted(SITE if d == "." else f"{SITE}/{d}" for d in found)


def fetch(path):
    url = COUNTER + urllib.parse.quote(path, safe="") + ".json"
    for wait in (5, 20, 60, None):          # 回線が切れただけなら、間を空けて読み直す
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "society-views/1.0"}), timeout=30) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")
        except OSError as e:
            if wait is None:
                raise
            print(f"{path}: {e}。{wait}秒後に読み直す")
            time.sleep(wait)


def count(status, body):
    """まだ一度も見られていないページは 404 と {"count":"0"} が返る。それ以外の失敗と区別する"""
    if status not in (200, 404):
        raise ValueError(f"HTTP {status}")
    digits = re.sub(r"\D", "", str(json.loads(body)["count"]))   # 「1 234」のように区切りが入る
    if not digits or (status == 404 and int(digits)):
        raise ValueError(f"読めない返事: {body[:80]}")
    return int(digits)


def collect(get=fetch, root=ROOT, wait=1):
    pages = {}
    for p in paths(root):
        pages[p] = count(*get(p))
        time.sleep(wait)
    total = count(*get("TOTAL"))
    if not total or total < max(pages.values()):
        raise ValueError(f"合計 {total} がおかしい")
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    return {"asof": now.isoformat(timespec="minutes"), "total": total, "pages": pages}


def main():
    try:
        got = collect()
    except Exception as e:
        print(f"::warning::回数を取れなかったので、前の数字を残す: {type(e).__name__}: {e}")
        return
    OUT.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(got, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
