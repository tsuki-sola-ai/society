#!/usr/bin/env python3
"""データベースと台帳から、ページが読む data/*.json と、文章の中の数字を書き出す。

  python scripts/build.py            # 書き出す
  python scripts/build.py --check    # 書き出した結果が今のファイルと同じかだけ調べる
"""
import json
import sys
from pathlib import Path

import figures
from bindings import Bind, bindings
from db import JAPAN, ROOT, dump_like, last, load_obs, load_sources, num, series


def find(node, path):
    for step in path:
        if isinstance(step, str) and isinstance(node, list):
            key, value = step.split("=", 1)
            node = next(r for r in node if str(r[key]) == value)
        else:
            node = node[step]
    return node


def label(period):
    """時点の書き方。FY2025 → 2025年度、2025-03 → 2025年3月、2025 → 2025年。"""
    if period.startswith("FY"):
        return period[2:] + "年度"
    return f"{period[:4]}年{int(period[5:7])}月" if "-" in period else period + "年"


def build_json(obs, sources, root=ROOT):
    """{ファイル名: 新しい中身} を返す。"""
    files = {}

    def load(name):
        if name not in files:
            files[name] = json.loads((Path(root) / "data" / name).read_text(encoding="utf-8"))
        return files[name]

    def now(indicator, area=JAPAN):
        got = last(obs, indicator, area)
        if got is None:
            raise SystemExit(f"{indicator} の値がデータベースにない")
        return got

    for b in bindings(load):
        if isinstance(b, Bind):
            find(load(b.file), b.path[:-1])[b.path[-1]] = now(b.indicator, b.area)[1]
            continue
        rows = find(load(b.file), b.path)
        pairs = isinstance(rows[0], list)
        have = {(r[0] if pairs else r[b.key]): r for r in rows}
        for per, v in series(obs, b.indicator):
            y = b.back(per)
            if y not in have:
                have[y] = [y, v] if pairs else {b.key: y}
                rows.append(have[y])
            have[y][1 if pairs else b.field] = v
        rows.sort(key=lambda r: r[0] if pairs else r[b.key])

    # 計算で出る値と、時点の書き方
    s = sources
    for r in load("pension.json"):
        r["kiso"], r["kosei"] = r["kiso_m"] + r["kiso_f"], r["kosei_m"] + r["kosei_f"]
    for r in load("pension_avg.json"):
        r["as_of"] = s["nenkin_kaitei" if r["id"] == "kiso_full" else "nenkin_gaikyo"]["as_of"]
    for key, form in {"pension_only": "{0}年調査", "work_share": "{1}年の所得", "savings_avg": "{0}年6月末", "savings_none": "{0}年6月末", "hard": "{0}年7月", "very_hard": "{0}年7月"}.items():
        y = int(now(f"ktyosa.elderly.{key}")[0])
        find(load("supports.json"), (f"id={key}",))["period"] = form.format(y, y - 1)
    find(load("supports.json"), ("id=deficit",))["period"] = now("kakei.elderly_single.deficit")[0] + "年平均"
    load("own_home.json")["year"] = int(now("kakei.single65.repair_avg")[0])
    gap = load("hogo_gap.json")
    gap["survey_year"] = int(now("ktyosa.elderly.income.median")[0])
    gap["income_year"] = gap["survey_year"] - 1
    y, hard = now("ktyosa.elderly.hard")
    gap["hard"] = [r for r in gap["hard"] if r["year"] != int(y)] + [{"year": int(y), "pct": hard, "very": now("ktyosa.elderly.very_hard")[1]}]
    for r in load("hogo_rate.json"):
        y = str(r["year"])
        if ("hihogo.elderly_households_fy", JAPAN, "FY" + y) in obs:
            if r.pop("hogo_period", None):
                r["kind"] = "月ごとの概数の平均"
        elif f"{y}-06" in {k[2] for k in obs if k[0] == "hihogo.elderly_households"}:
            r["hogo_period"], r["kind"] = f"{y}-06", "6月の概数"
        else:                                    # 新しい年の世帯数だけ先に出た。保護の数がそろうまで載せない
            r["wait"] = True
    files["hogo_rate.json"] = [dict((k, r[k]) for k in ("year", "hogo", "hogo_period", "all_k", "kind", "note") if k in r) for r in files["hogo_rate.json"] if not r.get("wait")]
    for r in load("reach.json"):
        ind = {"elderly_households": "hihogo.elderly_households", "elderly_share": "hihogo.elderly_share", "elderly_single": "hihogo.elderly_single_households"}.get(r["id"])
        if ind:
            per, v = now(ind)
            r.update(value=v if ind.endswith("share") else round(v / 1e4, 1), raw=v, as_of=per, period=f"令和{int(per[:4]) - 2018}年{int(per[5:])}月(概数)")
    res = load("reserve.json")
    end = res["history"]["rows"][-1]
    res["latest"].update(fy=end["fy"], asset_trillion=round(end["asset"] / 1e4, 1), gain_trillion=round(end["gain"] / 1e4, 1))
    res["history"]["period"] = f"{res['history']['rows'][0]['fy']}〜{end['fy']}年度"
    res["history"]["cum_published"] = now("gpif.cum")[1]
    fy = now("nenkin.shushi.benefit")[0]
    res["flow"]["fy"] = int(fy[2:])
    res["flow"]["to_special_account"] = num(obs[("gpif.to_special", JAPAN, fy)]["value"])
    for r in load("rent.json"):
        name = {"national": "全国", "aomori": "青森県", "osaka_pref": "大阪府", "tokyo": "東京都", "tokyo_ku": "東京23区"}.get(r["id"])
        if name:
            area = find(load("rent_area.json"), (f"name={name}",))
            r.update(rent=area["rent"], rent_paid=area["rent_paid"])
    laws = load("houritsu.json")
    for law, ind in (("kashikin", "jicc.over5"), ("kodomo", "ktyosa.child_poverty"), ("sousei", "idou.tokyo_ken"), ("houjinzei", "houjin.retained"), ("hatarakikata", "roudou.over60h")):
        find(laws, (f"id={law}", "points", -1))[0] = label(now(ind)[0])
    for law in laws:
        law["max"] = max([law["max"]] + [p[1] for p in law["points"]])
    charts = load("seiseki.json")
    find(charts, ("rows", "name=国の借金の少なさ"))["when"] = f"経済の大きさに対する割合、{now('zaimu.debt.日本')[0]}年"
    find(charts, ("rows", "name=税と社会保険料の軽さ"))["when"] = f"国民所得に対する割合、{now('zaimu.futan_kokusai.日本')[0]}年、5か国"
    for c in charts["series"].values():
        if isinstance(c, dict):
            c["to"] = max([c["to"]] + [p[0] for x in c["series"] for part in x["parts"] for p in part])
    # 取得先の一覧の「手元の時点」と、取得方法は、台帳に合わせる
    for q in load("questions.json"):
        for x in q["sources"]:
            ids = x.get("source_id")
            if ids and isinstance(ids, str) and x.get("method") != "自動" and ids != "rokyuka_jirei":
                x["as_of"] = s[ids]["as_of"]
    return files


def render(files, root=ROOT):
    return {name: dump_like((Path(root) / "data" / name).read_text(encoding="utf-8"), data) for name, data in files.items()}


def write(old_values, new_values, obs, sources, root=ROOT):
    """JSONと、文章の中の数字(data/claims.json)を書き直す。変わったものの一覧を返す。"""
    root, changed = Path(root), []
    for name, text in render(build_json(obs, sources, root), root).items():
        path = root / "data" / name
        if path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
            changed.append(f"data/{name}")
    for c in json.loads((root / "data" / "claims.json").read_text(encoding="utf-8")):
        before, after = figures.fill(c["text"], old_values), figures.fill(c["text"], new_values)
        path = root / c["file"]
        text = path.read_text(encoding="utf-8")
        if before not in text and after not in text:
            raise SystemExit(f"{c['file']} に「{before}」が見つからない。data/claims.json か文章を直す")
        if before != after and before in text:
            path.write_text(text.replace(before, after), encoding="utf-8")
            changed.append(f"{c['file']}: 「{before}」→「{after}」")
    return changed


if __name__ == "__main__":
    obs, sources = load_obs(), load_sources()
    if "--check" in sys.argv:
        values = figures.compute(obs, sources)
        bad = [n for n, t in render(build_json(obs, sources)).items() if (ROOT / "data" / n).read_text(encoding="utf-8") != t]
        for c in json.loads((ROOT / "data" / "claims.json").read_text(encoding="utf-8")):
            if figures.fill(c["text"], values) not in (ROOT / c["file"]).read_text(encoding="utf-8"):
                bad.append(f"{c['file']}: 「{figures.fill(c['text'], values)}」がない")
        if bad:
            print("データベースとページの数字が合っていない:", *bad, sep="\n - ")
            sys.exit(1)
        print("データベースとページの数字は一致")
    else:
        v = figures.compute(obs, sources)
        print("\n".join(write(v, v, obs, sources)) or "変更なし")
