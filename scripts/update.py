#!/usr/bin/env python3
"""新しい版の数字を、確かめてからデータベースに入れ、ページを書き直す。

  python scripts/update.py data/updates/2026-12-nenkin_gaikyo.json
  python scripts/update.py --none k_tyosa          # 見たが、新しい版はまだなかった

入れる数字のファイル:
{"source": "taiki", "period": "2026", "as_of": "2026年4月", "url": "https://…",
 "checks": ["元の表の合計と一致した、など確かめたこと"],
 "values": [{"indicator": "cfa.taiki", "value": 2435, "prev": 2254, "table": "1ページ"}]}

prev は、同じ資料に載っている「前の時点の値」。手元の値と違えば、別の表を読んだとみなして止まる。
資料に前の値が載っていないときは null にし、sums で合計を確かめる: {"sums": [{"like": "nenkin.kiso.m.", "total": 792972}]}
"""
import datetime
import json
import sys
from pathlib import Path

import build
import figures
from bindings import Bind, bindings
from db import JAPAN, ROOT, load_json, load_obs, load_sources, num, save_obs, save_sources


def next_month(source, today):
    """次に見る月。公表の月が決まっていればその月、決まっていなければ every か月あと。"""
    y, m = today.year, today.month
    if source.get("months"):
        later = [x for x in source["months"] if x > m]
        return f"{y}-{later[0]:02d}" if later else f"{y + 1}-{source['months'][0]:02d}"
    k = y * 12 + m - 1 + source["every"]
    return f"{k // 12}-{k % 12 + 1:02d}"


def problems(data, obs, sources):
    """入れる前に分かる間違い。1つでもあれば入れない。"""
    out, src = [], sources[data["source"]]
    given = {}
    for x in data["values"]:
        area, period = x.get("area", JAPAN), x.get("period", data["period"])
        given[(x["indicator"], area, period)] = x["value"]
        old = obs.get((x["indicator"], area, src["period"])) or None
        if old is None:
            past = sorted(k[2] for k in obs if k[0] == x["indicator"] and k[1] == area and k[2] < period)
            old = obs[(x["indicator"], area, past[-1])] if past else None
        if old is None:
            out.append(f"{x['indicator']}: データベースに前の値がない。指標の名前を確かめる")
        elif x.get("prev") is not None and abs(num(x["prev"]) - num(old["value"])) > 1e-9:
            out.append(f"{x['indicator']}: 資料の前の値 {x['prev']} が、手元の {old['value']} と違う。別の表か、数え方の違う数字かもしれない")
        elif x.get("prev") is None and not any(x["indicator"].startswith(s["like"]) for s in data.get("sums", [])) and not x.get("note"):
            out.append(f"{x['indicator']}: 前の値も合計もない。確かめた方法を note に書く")
    for s in data.get("sums", []):
        got = sum(v for (i, a, p), v in given.items() if i.startswith(s["like"]) and p == data["period"])
        if abs(got - s["total"]) > s.get("within", 0):
            out.append(f"{s['like']}* の合計 {got:,} が、資料の合計 {s['total']:,} と合わない")
    # ページが使う数字がそろっているか
    if data["period"] != src["period"]:
        need = {(b.indicator, b.area) for b in bindings(load_json) if isinstance(b, Bind) and b.source == src["id"]}
        lack = sorted(i for i, a in need if (i, a, data["period"]) not in given and (i, a, data["period"]) not in obs)
        if lack:
            out.append(f"ページが使う数字が足りない: {'、'.join(lack[:5])}{' ほか' if len(lack) > 5 else ''}({len(lack)}件)")
    return out


def add(data, obs, sources, today, by="Claude"):
    src = sources[data["source"]]
    for x in data["values"]:
        key = (x["indicator"], x.get("area", JAPAN), x.get("period", data["period"]))
        like = next(r for k, r in obs.items() if k[0] == key[0])
        obs[key] = dict(indicator=key[0], area=key[1], period=key[2], value=str(x["value"]), unit=like["unit"], source=data["url"],
                        fetched_at=today.isoformat(), source_id=src["id"], table=x.get("table", data.get("table", "")), by=by)
    src.update(period=data["period"], as_of=data["as_of"], url=data["url"], checked=today.isoformat(), next=next_month(src, today))


def main(argv):
    today, obs, sources = datetime.date.today(), load_obs(), load_sources()
    if argv[0] == "--none":
        for i in argv[1:]:
            s, month = sources[i], today.month % 12 + 1
            retry = f"{today.year + (month == 1)}-{month:02d}"
            s.update(checked=today.isoformat(), next=retry if s.get("months") else next_month(s, today))
            print(f"{s['name']}: 新しい版なし。次は {s['next']} に見る")
        save_sources(sources)
        return
    for path in argv:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        bad = problems(data, obs, sources)
        if bad:
            print("入れずに止めた:", *bad, sep="\n - ")
            sys.exit(1)
        before = figures.compute(obs, sources)
        add(data, obs, sources, today)
        changed = build.write(before, figures.compute(obs, sources), obs, sources)
        save_obs(obs)
        save_sources(sources)
        print(f"{sources[data['source']]['name']} を {data['as_of']} に更新", *changed, sep="\n - ")


if __name__ == "__main__":
    main(sys.argv[1:])
