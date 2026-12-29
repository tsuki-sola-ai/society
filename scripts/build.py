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
from db import JAPAN, ROOT, dump_json, load_obs, load_sources, num


def find(node, path):
    for step in path:
        if isinstance(step, str) and isinstance(node, list):
            key, value = step.split("=", 1)
            node = next(r for r in node if str(r[key]) == value)
        else:
            node = node[step]
    return node


def build_json(obs, sources, root=ROOT):
    """{ファイル名: 新しい中身} を返す。"""
    files = {}

    def load(name):
        if name not in files:
            files[name] = json.loads((Path(root) / "data" / name).read_text(encoding="utf-8"))
        return files[name]

    for b in bindings(load):
        period = sources[b.source].get("period")
        if isinstance(b, Bind):
            row = obs.get((b.indicator, b.area, period))
            if row is None:
                raise SystemExit(f"{b.indicator} の {period} の値がデータベースにない(出典 {b.source})")
            find(load(b.file), b.path[:-1])[b.path[-1]] = num(row["value"])
        else:
            rows = find(load(b.file), b.path)
            pairs = isinstance(rows[0], list)
            have = {(r[0] if pairs else r[b.key]): r for r in rows}
            for (ind, area, per), row in sorted(obs.items()):
                if ind != b.indicator or area != b.area if hasattr(b, "area") else ind != b.indicator or area != JAPAN:
                    continue
                y, v = b.back(per), num(row["value"])
                if y not in have:
                    new = [y, v] if pairs else {b.key: y}
                    have[y] = new
                    rows.append(new)
                if pairs:
                    have[y][1] = v
                else:
                    have[y][b.field] = v
            rows.sort(key=lambda r: r[0] if pairs else r[b.key])

    # 計算で出る値と、時点の書き方
    s = sources
    for r in load("pension.json"):
        r["kiso"], r["kosei"] = r["kiso_m"] + r["kiso_f"], r["kosei_m"] + r["kosei_f"]
    for r in load("pension_avg.json"):
        r["as_of"] = s["nenkin_kaitei" if r["id"] == "kiso_full" else "nenkin_gaikyo"]["as_of"]
    y = int(s["k_tyosa"]["period"])
    for key, text in {"pension_only": f"{y}年調査", "work_share": f"{y - 1}年の所得", "savings_avg": f"{y}年6月末", "savings_none": f"{y}年6月末",
                      "hard": f"{y}年7月", "very_hard": f"{y}年7月"}.items():
        find(load("supports.json"), (f"id={key}",))["period"] = text
    find(load("supports.json"), ("id=deficit",))["period"] = s["kakei_chosa"]["as_of"]
    load("own_home.json")["year"] = int(s["kakei_tanshin"]["period"])
    gap = load("hogo_gap.json")
    gap["survey_year"] = int(s["k_tyosa_shotoku"]["period"])
    gap["income_year"] = gap["survey_year"] - 1
    hard = [r for r in gap["hard"] if r["year"] != y]
    f = lambda k: num(obs[(f"ktyosa.elderly.{k}", JAPAN, str(y))]["value"])
    gap["hard"] = hard + [{"year": y, "pct": f("hard"), "very": f("very_hard")}]
    res = load("reserve.json")
    last = res["history"]["rows"][-1]
    res["latest"].update(fy=last["fy"], asset_trillion=round(last["asset"] / 1e4, 1), gain_trillion=round(last["gain"] / 1e4, 1))
    res["history"]["period"] = f"{res['history']['rows'][0]['fy']}〜{last['fy']}年度"
    res["history"]["cum_published"] = num(obs[("gpif.cum", JAPAN, s["gpif"]["period"])]["value"])
    res["flow"]["fy"] = int(s["nenkin_shushi"]["period"][2:])
    for r in load("rent.json"):
        name = {"national": "全国", "aomori": "青森県", "osaka_pref": "大阪府", "tokyo": "東京都", "tokyo_ku": "東京23区"}.get(r["id"])
        if name:
            row = find(load("rent_area.json"), (f"name={name}",))
            r.update(rent=row["rent"], rent_paid=row["rent_paid"])
    for law, src in (("kashikin", "tajusaimu"), ("sousei", "jumin_ido"), ("houjinzei", "houjin"), ("hatarakikata", "karoshi_hakusho")):
        find(load("houritsu.json"), (f"id={law}", "points", -1))[0] = s[src]["as_of"]
    # 取得先の一覧の「手元の時点」は、台帳に合わせる
    for q in load("questions.json"):
        for x in q["sources"]:
            if x.get("source_id") in s and x.get("method") == "手動":
                x["as_of"] = s[x["source_id"]]["as_of"]
    return files


def render(files):
    out = {}
    for name, data in files.items():
        out[name] = json.dumps(data, ensure_ascii=False, indent=2) + "\n" if name == "questions.json" else dump_json(data)
    return out


def write(old_values, new_values, obs, sources, root=ROOT):
    """JSONと、文章の中の数字(data/claims.json)を書き直す。変わったものの一覧を返す。"""
    root, changed = Path(root), []
    for name, text in render(build_json(obs, sources, root)).items():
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
