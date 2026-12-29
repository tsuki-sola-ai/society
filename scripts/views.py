#!/usr/bin/env python3
"""ページが見られた回数を GoatCounter から取り、data/views.json に保存する。1日1回、AIは使わない。
見る人のブラウザーが GoatCounter を止めていても、サイトの中のファイルを読むだけなので数字が出る。
1つでも取れなければ何も書かず、前の数字と時点を残す。
計測のタグ(count.js)があるページを自分で探すので、ページを足したときの作業はない。"""
import datetime
import http.client
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "views.json"
SITE = "/society"
HOST = "tsuki-sola.goatcounter.com"
TAG = "gc.zgo.at/count.js"


def paths(root=ROOT):
    """計測しているページ。GoatCounter は末尾のスラッシュを外して記録する"""
    found = [p.parent.relative_to(root).as_posix() for p in root.rglob("index.html") if TAG in p.read_text(encoding="utf-8")]
    return sorted(SITE if d == "." else f"{SITE}/{d}" for d in found)


class Counter:
    """1本の接続を使い回して読む。GoatCounter はGitHub からの接続を、し始めに切ることが多い(2026年12月の試しでは20回に3回ほどつながった)。30秒おきにつなぎ直す"""
    WAITS = (30,) * 24 + (None,)

    def __init__(self):
        self.conn, self.age = None, 0

    def __call__(self, path):
        for wait in self.WAITS:
            try:
                if not self.conn:
                    self.conn = http.client.HTTPSConnection(HOST, timeout=30)
                self.conn.request("GET", f"/counter/{urllib.parse.quote(path, safe='')}.json", headers={"User-Agent": "society-views/1.0"})
                r = self.conn.getresponse()
                body = r.read().decode("utf-8", "replace")
                self.age = max(self.age, int(r.headers.get("Age") or 0))
                return r.status, body
            except (OSError, http.client.HTTPException) as e:
                self.conn = None
                if wait is None:
                    raise
                print(f"{path}: {type(e).__name__}。{wait}秒後につなぎ直す", flush=True)
                time.sleep(wait)


def count(status, body):
    """まだ一度も見られていないページは 404 と {"count":"0"} が返る。それ以外の失敗と区別する"""
    if status not in (200, 404):
        raise ValueError(f"HTTP {status}")
    digits = re.sub(r"\D", "", str(json.loads(body)["count"]))   # 「1 234」のように区切りが入る
    if not digits or (status == 404 and int(digits)):
        raise ValueError(f"読めない返事: {body[:80]}")
    return int(digits)


def collect(get=None, root=ROOT, wait=1):
    get = get or Counter()
    pages = {}
    for p in paths(root):
        pages[p] = count(*get(p))
        time.sleep(wait)
    total = sum(pages.values())            # GoatCounter の合計は別の時刻の数字が返り、足し算と合わないことがある
    if not total:
        raise ValueError("どのページも0回になっている")
    # GoatCounter は数字を最長4時間とっておいて返す。いちばん古い数字の時刻を「時点」にする
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))) - datetime.timedelta(seconds=getattr(get, "age", 0))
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
