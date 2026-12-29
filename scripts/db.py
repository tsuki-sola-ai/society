"""数字の置き場所(data/observations.csv)と、出典の台帳(data/sources.json)の読み書き。

1行が1つの観測値。指標・地域・時点の3つが鍵で、同じ鍵の行は1つだけ。
手で書き換えず、scripts/koushin.py を通して足す。
SQLite で調べたいとき: python scripts/db.py society.db
"""
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ["indicator", "area", "period", "value", "unit", "source", "fetched_at", "source_id", "table", "by"]
JAPAN = "00000"


def num(text):
    """CSVの文字を、整数か小数に戻す。"""
    text = str(text)
    return float(text) if "." in text else int(text)


def load_obs(root=ROOT):
    with (Path(root) / "data" / "observations.csv").open(encoding="utf-8", newline="") as f:
        rows = [{k: (r.get(k) or "") for k in FIELDS} for r in csv.DictReader(f)]
    return {(r["indicator"], r["area"], r["period"]): r for r in rows}


def save_obs(obs, root=ROOT):
    rows = sorted(obs.values(), key=lambda r: (r["indicator"], r["area"], r["period"]))
    for r in rows:
        for v in r.values():
            if any(c in str(v) for c in ',"\n'):
                raise ValueError(f"値にカンマ・引用符・改行は使えない: {v}")
    with (Path(root) / "data" / "observations.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def series(obs, indicator, area=JAPAN):
    """1つの指標を、時点の古い順に [(時点, 値)] で返す。"""
    return sorted((k[2], num(r["value"])) for k, r in obs.items() if k[0] == indicator and k[1] == area)


def last(obs, indicator, area=JAPAN):
    """1つの指標の、いちばん新しい (時点, 値)。なければ None。"""
    got = [k[2] for k in obs if k[0] == indicator and k[1] == area]
    return (max(got), num(obs[(indicator, area, max(got))]["value"])) if got else None


def load_sources(root=ROOT):
    return {s["id"]: s for s in json.loads((Path(root) / "data" / "sources.json").read_text(encoding="utf-8"))}


def save_sources(sources, root=ROOT):
    text = "[\n" + ",\n".join(json.dumps(s, ensure_ascii=False) for s in sources.values()) + "\n]\n"
    (Path(root) / "data" / "sources.json").write_text(text, encoding="utf-8")


def load_json(name, root=ROOT):
    return json.loads((Path(root) / "data" / name).read_text(encoding="utf-8"))


def _lines(x):
    """並びは1行に1件、まとまりは1行に1項目で書く。"""
    flat = lambda v: json.dumps(v, ensure_ascii=False)
    if isinstance(x, list):
        return "[\n" + ",\n".join(flat(v) for v in x) + "\n]\n"
    body = lambda v: "[\n " + ",\n ".join(flat(r) for r in v) + "\n]" if isinstance(v, list) and v and isinstance(v[0], dict) else flat(v)
    return "{\n" + ",\n".join(flat(k) + ": " + body(v) for k, v in x.items()) + "\n}\n"


STYLES = [_lines, lambda x: json.dumps(x, ensure_ascii=False, indent=1) + "\n", lambda x: json.dumps(x, ensure_ascii=False, indent=2) + "\n",
          lambda x: json.dumps(x, ensure_ascii=False) + "\n"]


def dump_like(old, data):
    """今のファイルと同じ書き方で書く。変わった数字だけが差分に出るようにするため。"""
    was = json.loads(old)
    style = next((f for f in STYLES if f(was).strip() == old.strip()), STYLES[1])
    text = style(data)
    return text if old.endswith("\n") else text.rstrip("\n")


def to_sqlite(path):
    obs, sources = load_obs(), load_sources()
    Path(path).unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.execute("create table observations (indicator, area, period, value real, unit, source, fetched_at, source_id, tbl, by, primary key (indicator, area, period))")
    con.executemany("insert into observations values (?,?,?,?,?,?,?,?,?,?)", [tuple(r[k] for k in FIELDS) for r in obs.values()])
    con.execute("create table sources (id primary key, name, publisher, period, as_of, next, checked)")
    con.executemany("insert into sources values (?,?,?,?,?,?,?)", [tuple(s.get(k) for k in ("id", "name", "publisher", "period", "as_of", "next", "checked")) for s in sources.values()])
    con.commit()
    print(f"{path}: 数字 {len(obs)} 行、出典 {len(sources)} 件")


if __name__ == "__main__":
    to_sqlite(sys.argv[1] if len(sys.argv) > 1 else "society.db")
