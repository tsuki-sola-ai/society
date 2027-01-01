#!/usr/bin/env python3
"""data/ 以下の検算。おかしな数字がサイトに出る前に止めるためのもの。
失敗すると終了コード1で終わり、ワークフローはコミットせずに止まる。"""
import json
import sys
from pathlib import Path

from db import FIELDS, last, load_obs, load_sources

DATA = Path(__file__).resolve().parent.parent / "data"
errors = []


def check(cond, msg):
    if not cond:
        errors.append(msg)


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


# 年金月額の分布: 男女の合計が総数と一致し、公表の合計とも一致すること
pension = load("pension.json")
check(len(pension) == 31, "pension: 階級は31個のはず")
for row in pension:
    check(row["kiso"] == row["kiso_m"] + row["kiso_f"], f"pension: 基礎のみの男女計が不一致 ({row['label']})")
    check(row["kosei"] == row["kosei_m"] + row["kosei_f"], f"pension: 厚生年金の男女計が不一致 ({row['label']})")
# 資料に載っている合計は、データベースに一緒に入っている
db = load_obs()
PUBLISHED_TOTALS = {k: last(db, f"nenkin.{k}.total")[1] for k in ("kiso", "kosei")}
for key, total in PUBLISHED_TOTALS.items():
    got = sum(row[key] for row in pension)
    check(got == total, f"pension: {key} の合計 {got:,} が公表値 {total:,} と不一致")

# 必要な額(生活保護の基準): 生活扶助と住宅扶助の上限が、常識的な範囲にあること
thresholds = {row["id"]: row for row in load("thresholds.json")}
check(set(thresholds) == {"rural", "tokyo"}, "thresholds: rural と tokyo が必要")
if set(thresholds) == {"rural", "tokyo"}:
    check(50_000 < thresholds["rural"]["living"] < thresholds["tokyo"]["living"] < 120_000, "thresholds: 生活扶助が想定範囲外")
    check(15_000 < thresholds["rural"]["rent"] < thresholds["tokyo"]["rent"] < 80_000, "thresholds: 住宅扶助が想定範囲外")

# 年金の平均額: 基礎のみ < 満額 < 厚生年金の順で、分布から概算した平均とも大きくずれないこと
avg = {row["id"]: row["amount"] for row in load("pension_avg.json")}
check(set(avg) == {"kiso", "kiso_full", "kosei"}, "pension_avg: kiso, kiso_full, kosei が必要")
if set(avg) == {"kiso", "kiso_full", "kosei"}:
    check(30_000 < avg["kiso"] < avg["kiso_full"] < avg["kosei"] < 300_000, "pension_avg: 金額の大小関係が想定と違う")
    for key in ["kiso", "kosei"]:
        people = sum(row[key] for row in pension)
        rough = sum(row[key] * (row["low"] + 0.5) * 10_000 for row in pension) / people
        check(abs(rough - avg[key]) < 8_000, f"pension_avg: {key} の平均 {avg[key]:,} が分布からの概算 {rough:,.0f} と離れすぎ")

# 家計簿: 費目の合計が、公表されている消費支出と非消費支出に一致すること(端数の丸めで数円ずれる)
kakei = load("kakei.json")
KAKEI_PUBLISHED = {k: last(db, f"kakei.elderly_single.published_{k}")[1] for k in ("spend", "tax")}
for kind, total in KAKEI_PUBLISHED.items():
    got = sum(row["amount"] for row in kakei if row["kind"] == kind)
    check(abs(got - total) <= 5, f"kakei: {kind} の合計 {got:,} が公表値 {total:,} と不一致")
check(all(row["amount"] > 0 and row.get("label") for row in kakei), "kakei: 金額か表示名が欠けている費目がある")

# 暮らせている理由の数字: 必要な項目が揃い、割合は0〜100に収まること
supports = {row["id"]: row for row in load("supports.json")}
for key in ["own_home", "rent_single", "rent_single_osaka", "single_under5", "pension_only", "work_share",
            "deficit", "savings_avg", "savings_none", "hard", "very_hard"]:
    check(key in supports, f"supports: {key} がない")
for row in supports.values():
    if row["unit"] == "%":
        check(0 < row["value"] < 100, f"supports: {row['id']} の割合 {row['value']} が範囲外")
if "deficit" in supports:
    spend = sum(r["amount"] for r in kakei if r["kind"] == "spend")
    check(20_000 < supports["deficit"]["value"] < spend, "supports: 毎月の不足が想定範囲外")

# 賃貸の家賃: 住宅・土地統計調査の、65歳以上単身・借家の平均家賃
rent = {row["id"]: row for row in load("rent.json")}
for key in ["national", "aomori", "tokyo_ku", "national_public", "national_private"]:
    check(key in rent, f"rent: {key} がない")
if {"national", "national_public", "national_private"} <= rent.keys():
    check(rent["national_public"]["rent"] < rent["national"]["rent"] < rent["national_private"]["rent"], "rent: 公営 < 全体 < 民営 になっていない")
for row in rent.values():
    check(10_000 < row["rent"] <= row["rent_paid"] < 150_000, f"rent: {row['id']} の家賃が想定範囲外")
if {"national", "aomori", "tokyo_ku"} <= rent.keys():
    check(rent["aomori"]["rent"] < rent["national"]["rent"] < rent["tokyo_ku"]["rent"], "rent: 地域の大小関係が想定と違う")

# 地域ごとの家賃: 47都道府県と21大都市がそろい、本編で使う値と一致すること
area = load("rent_area.json")
check(sum(r["kind"] == "pref" for r in area) == 47, "rent_area: 都道府県が47件でない")
check(sum(r["kind"] == "city" for r in area) == 21, "rent_area: 大都市が21件でない")
check(all(10_000 < r["rent"] <= r["rent_paid"] < 150_000 for r in area), "rent_area: 家賃が想定範囲外の地域がある")
check(all(20_000 < r["private_small"] <= r["private_small_paid"] < 150_000 for r in area), "rent_area: 民間の家賃が想定範囲外の地域がある")
check(sum(r["private_small"] > r["rent"] for r in area) >= 60, "rent_area: 民間の家賃が、公営を含む平均より安い地域が多すぎる")
by_name = {r["name"]: r["rent"] for r in area}
for key, name in [("national", "全国"), ("aomori", "青森県"), ("tokyo_ku", "東京23区"), ("tokyo", "東京都"), ("osaka_pref", "大阪府")]:
    if key in rent:
        check(by_name.get(name) == rent[key]["rent"], f"rent_area: {name} が rent.json と一致しない")
check(Path(ROOT / "nenkin" / "chiiki" / "index.html").exists() if "ROOT" in globals() else True, "地域ごとのページがない")

# 持ち家の修繕費: 家計調査の平均と持家率。家賃地代との合計が住居の計と合うこと
own = load("own_home.json")
check(50 < own["own_rate"] < 100 and 0 < own["repair_avg"] < 50_000, "own_home: 持家率か修繕費が想定範囲外")
check(abs(own["repair_avg"] + own["rent_avg"] - own["housing_avg"]) <= 5, "own_home: 修繕費と家賃地代の合計が住居の計と合わない")

# 少ない収入で暮らす高齢者世帯: 分布が低い階級から連続し、割合が現実的であること
gap = load("hogo_gap.json")
dist = gap["elderly_income_dist"]
check(dist[0]["lo"] == 0 and all(a["hi"] == b["lo"] for a, b in zip(dist, dist[1:])), "hogo_gap: 所得階級が連続していない")
check(5 < sum(d["pct"] for d in dist if d["hi"] <= 100) < 30, "hogo_gap: 年収100万円未満の割合が想定範囲外")
check(any(r["year"] == gap["survey_year"] and r.get("hogo") for r in load("hogo_rate.json")), "hogo_gap: 調査年の保護世帯数が hogo_rate.json にない")
check(all(8 < p["rate"] < 25 for p in gap["poverty"]), "hogo_gap: 貧困率が想定範囲外")

# 保護を受ける割合: 年の昇順で、割合が現実的な範囲にあること
hogo_rate = load("hogo_rate.json")
check([r["year"] for r in hogo_rate] == sorted({r["year"] for r in hogo_rate}), "hogo_rate: 年が昇順でないか重複している")
for row in hogo_rate:
    check(row.get("hogo") is not None or row.get("hogo_period"), f"hogo_rate: {row['year']} に世帯数も参照月もない")
    if row.get("hogo") is not None:
        rate = row["hogo"] / (row["all_k"] * 1000) * 100
        check(3 < rate < 10, f"hogo_rate: {row['year']} の割合 {rate:.1f}% が想定範囲外")

# 今後の見通し: 実績か推計かの区別と出典が、すべての行に付いていること
outlook = load("outlook.json")
for row in outlook:
    check(row.get("kind") in ("実績", "推計"), f"outlook: {row.get('id')} に 実績/推計 の区別がない")
    check(bool(row.get("source")) and bool(row.get("period")), f"outlook: {row.get('id')} に出典か時点がない")

# 受給実態: 月次更新される3項目の整合
reach = {row["id"]: row for row in load("reach.json")}
for key in ["elderly_households", "elderly_share", "elderly_single", "pension_rate",
            "applications_2024", "starts_2024", "kyoto_consult", "kyoto_apply",
            "ratio_income", "ratio_asset"]:
    check(key in reach, f"reach: {key} がない")
if not errors:
    hh, single, share = reach["elderly_households"], reach["elderly_single"], reach["elderly_share"]
    check(500_000 <= hh["raw"] <= 1_500_000, f"reach: 高齢者世帯数 {hh['raw']:,} が想定範囲外")
    check(0.7 * hh["raw"] <= single["raw"] <= hh["raw"], "reach: 単身世帯数が高齢者世帯数と整合しない")
    check(40 <= share["raw"] <= 70, f"reach: 高齢者世帯の割合 {share['raw']} が想定範囲外")
    check(abs(hh["value"] - round(hh["raw"] / 1e4, 1)) < 0.05, "reach: 高齢者世帯の表示値が raw と不一致")
    check(abs(single["value"] - round(single["raw"] / 1e4, 1)) < 0.05, "reach: 単身世帯の表示値が raw と不一致")
    check(hh.get("as_of") == single.get("as_of") == share.get("as_of"), "reach: 月次3項目の時点が揃っていない")

# 蓄積テーブル: 列が揃い、同じ指標・地域・時点の重複がなく、最新月がページの数字と一致すること
import csv

with (DATA / "observations.csv").open(encoding="utf-8", newline="") as f:
    obs = list(csv.DictReader(f))
check(bool(obs) and list(obs[0].keys()) == FIELDS, "observations: 列が想定と違う")
for r in obs:
    check(not any(ch in str(val) for val in r.values() for ch in ',"\n'), f"observations: 値にカンマ・引用符・改行を含めない ({r['indicator']} {r['period']})")
keys = [(r["indicator"], r["area"], r["period"]) for r in obs]
check(len(keys) == len(set(keys)), "observations: 同じ指標・地域・時点の行が重複している")
for r in obs:
    try:
        float(r["value"])
    except ValueError:
        check(False, f"observations: 値が数値でない ({r})")
if not errors:
    latest = {}
    for r in obs:
        if r["area"] == "00000" and r["period"] > latest.get(r["indicator"], ("", ""))[0]:
            latest[r["indicator"]] = (r["period"], float(r["value"]))
    pairs = [("hihogo.elderly_households", "elderly_households"), ("hihogo.elderly_share", "elderly_share"),
             ("hihogo.elderly_single_households", "elderly_single")]
    for indicator, rid in pairs:
        period, value = latest.get(indicator, ("", None))
        check(period == reach[rid].get("as_of") and value == reach[rid]["raw"],
              f"observations: {indicator} の最新値がページの数字と一致しない")

# 年金の積立金: GPIFの年度別の数字が連続し、累積が公表値と一致すること。見通しは今の水準から始まること
reserve = load("reserve.json")
hist = reserve["history"]["rows"]
check([r["fy"] for r in hist] == list(range(hist[0]["fy"], hist[0]["fy"] + len(hist))), "reserve: 運用実績の年度が連続していない")
check(sum(r["gain"] for r in hist) == reserve["history"]["cum_published"], "reserve: 年度ごとの収益の合計が公表の累積収益と一致しない")
check(all(100_000 < r["asset"] < 5_000_000 for r in hist), "reserve: 運用資産額が想定範囲外の年度がある")
check(abs(hist[-1]["asset"] / 1e4 - reserve["latest"]["asset_trillion"]) < 0.1, "reserve: 最新年度の運用資産額が latest と一致しない")
flow = reserve["flow"]
check(abs(flow["premium"] + flow["tax"] - flow["benefit"]) / flow["benefit"] < 0.1, "reserve: 保険料と税金の合計が給付から離れすぎ")
check(0 <= flow["to_special_account"] < flow["benefit"], "reserve: 年金の会計への納付額が想定範囲外")
for c in reserve["financing"]["cases"]:
    check(abs(c["premium"] + c["tax"] + c["reserve"] - c["total"]) <= 20, f"reserve: {c['name']} の財源の内訳が合計と合わない")
for c in reserve["outlook"]["cases"]:
    fys = [r["fy"] for r in c["rows"]]
    check(fys == sorted(set(fys)) and fys[0] == 2024, f"reserve: {c['name']} の見通しの年度が昇順でないか2024年度から始まらない")
    check(280 < c["rows"][0]["kosei"] + c["rows"][0]["kokumin"] < 330, f"reserve: {c['name']} の2024年度の積立金が想定範囲外")
    check(all(r["kosei"] >= 0 and r["kokumin"] >= 0 for r in c["rows"]), f"reserve: {c['name']} にマイナスの積立金がある")
check(reserve["outlook"].get("kind") == "推計", "reserve: 見通しに 推計 の区別がない")
for key in ["history", "latest", "flow", "financing", "outlook", "replacement", "kiso_full"]:
    check(bool(reserve[key].get("source", {}).get("url")), f"reserve: {key} に出典がない")

# 老朽化: 47都道府県の合計が、国の公表値(道路メンテナンス年報 2025年度)と一致すること
rokyuka = load("rokyuka.json")
ken = rokyuka["ken"]
check(len(ken) == 47 and len({tuple(k["at"]) for k in ken}) == 47, "rokyuka: 都道府県が47でないか、地図の位置が重なっている")
for key, total in {"need": 48494, "started": 33541, "done": 21833, "bad": 44669, "bridges": 661931, "pop": 122972528}.items():
    check(sum(k[key] for k in ken) == total, f"rokyuka: {key} の合計が公表値と合わない")
check(all(k["done"] <= k["started"] <= k["need"] for k in ken), "rokyuka: 完了、着手、必要の大小が合わない")
for s in rokyuka["size"]:
    check(s["slow"] + s["fast"] <= 100 and 0 < s["done"] <= 100, f"rokyuka: {s['name']} の割合が範囲外")
for s in rokyuka["school"]:
    check(sum(s["n"]) == 1057, f"rokyuka: 学校の計画 {s['name']} の合計が1,057にならない")
for s in rokyuka["kinds"]:
    check(s["now"] < s["y2030"] < s["y2040"] <= 100, f"rokyuka: {s['name']} の50年以上の割合が増えていない")

rmap = load("rokyuka_map.json")
check(set(rmap["shapes"]) == {k["name"] for k in ken}, "rokyuka_map: 地図の都道府県が合わない")
check(sum(u[2] for u in rmap["urgent"]) + sum(rmap["urgent_pref"].values()) == 480, "rokyuka_map: 緊急の橋の合計が公表値(14+466)と合わない")
check(sum(k["soon"] for k in ken) == 44072 and sum(k["later"] for k in ken) == 325708 and sum(k["fine"] for k in ken) == 291554, "rokyuka: 段階ごとの橋の合計が公表値と合わない")

# 文章の中の数字(data-f)は、データの値と同じにしておく。もとの数字とも合わせる
import re
facts = rokyuka["facts"]
# お金の順番。文章の数字(rokyuka/ の #kensa)と合わなくなったら、文章も直す
def order(f):
    return [k["short"] for k in sorted(ken, key=f, reverse=True)]
check([s["bridges"] for s in (rokyuka["size"][0], rokyuka["size"][-1])] == [32.2, 2.2] and [s["done"] for s in (rokyuka["size"][0], rokyuka["size"][-1])] == [66, 73], "rokyuka: 町の大きさ別の橋の数と割合が、文章(#ryou の箱)と違う")
by_money, by_done, by_all = order(lambda k: k["repair"] / k["need"]), order(lambda k: k["done"] / k["need"]), order(lambda k: k["repair"] / k["bridges"])
check(all(k["repair"] > 0 for k in ken) and round(sum(k["repair"] for k in ken), -4) == 370000, "rokyuka: 橋の補助事業の合計が、文章の約3,700億円と合わない")
check([by_money.index("兵庫"), by_all.index("兵庫"), by_money.index("茨城"), by_done.index("茨城"), by_done.index("秋田")] == [9, 33, 2, 43, 46] and len(set(by_money[:10]) & set(by_done[:10])) == 6, "rokyuka: お金と修繕の順番が文章と違う")
for page in ["rokyuka/index.html", "rokyuka/hoka/index.html"]:
    for key, text in re.findall(r'data-f="(\w+)">([^<]*)<', (DATA.parent / page).read_text(encoding="utf-8")):
        check(facts.get(key) == text, f"{page}: {key} の数字がデータと違う")
by_soon = sorted(ken, key=lambda k: -k["soon"])
per = sorted(k["bridges"] / k["pop"] * 1000 for k in ken)
bridge, tunnel = rokyuka["danger"][:2]
check([facts["top_ken"], facts["second_ken"]] == [k["name"] for k in by_soon[:2]] and [facts["top_n"], facts["second_n"]] == [f"{k['soon']:,}" for k in by_soon[:2]], "rokyuka: 橋の多い県の順位が文章と違う")
check(facts["max_per"] == f"{per[-1]:.1f}" and facts["min_per"] == f"{per[0]:.1f}", "rokyuka: 千人当たりの橋の最大と最小が文章と違う")
check(facts["bridge_share"] == str(round(bridge["of"] / (bridge["early"] + bridge["urgent"]))) and facts["tunnel_share"] == str(round(tunnel["of"] / (tunnel["early"] + tunnel["urgent"]))), "rokyuka: 何分の1かが文章と違う")
check(facts["now50"] == str(rokyuka["kinds"][0]["now"]) and facts["y2040"] == str(rokyuka["kinds"][0]["y2040"]), "rokyuka: 50年以上の橋の割合が文章と違う")

# 手元に残るお金: 引き算が合い、文章の結論(足りないのは働いていない一人暮らし、働く世帯の平均は残る)が今の数字で成り立つこと
tedori = load("tedori.json")
tt = {t["id"]: t for t in tedori["types"]}
tg = lambda i, g: next(x for x in tt[i]["groups"] if x["g"] == g)
for t in tedori["types"]:
    for x in t["groups"]:
        check(x["net"] - x["spend"] - x["loan"] == x["left"] and abs(x["income"] - x["tax"] - x["net"]) <= 2, f"tedori: {t['id']} の引き算が合わない")
        check(sum(x[k] or 0 for k in ("food", "home", "util", "med", "move", "edu", "other")) == x["spend"], f"tedori: {t['id']} の費目の合計が支出と合わない")
    check(t["pick"] == next(x["g"] for x in t["groups"] if x["g"] and x["n"] >= 100), f"tedori: {t['id']} の選び方が説明と違う")
check(all(tg(i, 0)["left"] > 0 for i in tt if i != "nowork1") and tg("nowork1", 0)["left"] < 0, "tedori: 「働く世帯は平均では残り、働いていない一人暮らしは足りない」が成り立たない")
low = tg("nowork1", 1)
check((round(low["left"] / -1e4, 1), round(low["left"] * -12 / 1e4), round(low["hh"] / 1e4), round(low["hh"] / tedori["all_households"] * 100)) == (1.9, 23, 537, 10), "tedori: 足りない額か世帯の数が文章と違う")
books = {b["id"]: b for b in tedori["books"]}
for b in tedori["books"]:
    check(sum(v for _, v in b["inc"]) - b["tax"] == b["net"] and all(v >= 0 for _, v in b["inc"]), f"tedori: 家計簿 {b['id']} の収入の内訳が手取りと合わない")
    check(b["net"] - sum(b[k] or 0 for k in ("food", "home", "util", "med", "move", "edu", "other", "loan")) == b["left"] and b["n"] >= 100, f"tedori: 家計簿 {b['id']} の引き算か世帯の数が合わない")
rent, bo = books["n-rent"], books["boshi"]
check((round(rent["left"] / -1e4, 1), round(rent["hh"] / 1e4), round(rent["net"] / 1e4, 1), round((rent["home"] + rent["loan"]) / 1e4, 1), round(tg("nowork1", 0)["left"] / -1e4, 1)) == (4.2, 104, 10.3, 4.4, 1.8), "tedori: 民間の賃貸に住む、働いていない一人暮らしの数字が文章と違う")
check((round(bo["left"] / 1e4, 1), round(bo["hh"] / tedori["boshi"]["all_hh"] * 10), round(dict(bo["inc"])["手当などの給付"] / 1e4, 1), round((bo["left"] - dict(bo["inc"])["手当などの給付"]) / 1e3)) == (5.4, 8, 4.9, 5), "tedori: 母子世帯の数字が文章と違う")
check(round(dict(books["n-low"]["inc"])["年金"] / low["income"] * 100) == 85, "tedori: 年金の割合が文章と違う")
sh = tedori["shien"]
for g in sh["groups"]:
    check(g["food"] + g["home"] + g["util"] + g["tel"] == g["total"], f"tedori: 食料支援の世帯({g['name']})の合計が合わない")
solo, oya = sh["groups"]
check((sh["n"], round(solo["food"] / 1e4, 1), round(solo["other_food"] / 1e4, 1), round(solo["food"] / solo["other_food"] * 100), round(oya["food"] / 1e4, 1), round(oya["other_food"] / 1e4, 1), round((1 - oya["food"] / oya["other_food"]) * 100), oya["other_food"] == bo["food"], sh["median_income"], sh["median_total"], round(sh["over"])) == (8487, 2.5, 4.9, 50, 3.8, 6.1, 37, True, 100000, 99000, 45), "tedori: 食料支援の世帯の数字が文章と違う")
ya = tedori["rent"]; ap = {r["name"]: r["apart"] for r in ya["rows"]}
check((len(ap), min(ap.values()) > ya["now"], max(ap, key=ap.get), round(ap["東京23区"] / 1e4, 1), round(ya["now"] / 1e4, 1), round((rent["left"] + ya["now"] - ap["東京23区"]) / -1e4, 1)) == (13, True, "東京23区", 7.9, 4.3, 7.8) and ya["now"] <= rent["home"], "tedori: 募集中の家賃の数字が文章と違う")
check(ya["now65"] == next(r for r in load("rent.json") if r["id"] == "national_private")["rent"] and all(r["live"] in (None, {a["name"]: a["private_small"] for a in area}.get(r["name"])) for r in ya["rows"]), "tedori: 年金のページの家賃と合わない")
homes = {(h["who"], h["kind"]): h for h in tedori["homes"]}
check((round(homes["働く一人暮らし", "loan"]["loan"] / 1e4, 1), round(homes["働いていない一人暮らし", "loan"]["loan"] / 1e4, 1), low["loan"], round((tg("work1", 0)["home"]) / 1e4, 1)) == (6.4, 3.8, 504, 3.5), "tedori: ローンか住まいの費用が文章と違う")
pref = tedori["pref"]
place = lambda key: [p["name"] for p in sorted(pref, key=lambda p: -p[key])]
check(len(pref) == 47 and all(p["net"] - p["spend"] - p["loan"] == p["left"] for p in pref + [tedori["japan"]]), "tedori: 都道府県の数か引き算が合わない")
tokyo = next(p for p in pref if p["name"] == "東京都")
check((place("left")[0], place("left")[-1], place("left").index("東京都"), place("net")[0], place("spend")[0]) == ("福井県", "長崎県", 2, "東京都", "東京都"), "tedori: 都道府県の順位が文章と違う")
check([round(v / 1e4, 1) for v in (max(p["left"] for p in pref), min(p["left"] for p in pref), tokyo["net"], tokyo["left"])] == [15.4, 8.8, 55.3, 15.0] and (min(p["n"] for p in pref), max(p["n"] for p in pref)) == (190, 870), "tedori: 都道府県の金額が文章と違う")

old = [(net, spend) for _, net, spend in tedori["elderly"][1:]]
check([round((a - b) / 1e3) for a, b in old] == [-30, 7] and round((old[0][1] - old[1][1]) / 1e3) == 34 and abs(old[0][0] / old[1][0] - 1) < 0.05, "tedori: 高齢の一人暮らしの年齢ごとの差が文章と違う")

# 問いの台帳: 一覧と管理ページの元になる。ページとデータファイルが実在すること
ROOT = DATA.parent
questions = load("questions.json")
check(bool(questions), "questions: 問いが1つもない")
indicators = {r["indicator"] for r in obs}
ledger = load_sources()
for q in questions:
    for key in ["id", "title", "conclusion", "summary", "url", "sources"]:
        check(bool(q.get(key)), f"questions: {q.get('id')} に {key} がない")
    check((ROOT / q.get("url", "") / "index.html").is_file(), f"questions: {q.get('url')} のページがない")
    for s in q.get("sources", []):
        for key in ["name", "publisher", "url", "frequency", "method", "data", "file"]:
            check(bool(s.get(key)), f"questions: {q.get('id')} の取得先 {s.get('name')} に {key} がない")
        check(s.get("method") in ("自動", "手動"), f"questions: 取得方法は 自動 か 手動 ({s.get('name')})")
        ids = s.get("source_id") or []
        check(bool(ids), f"questions: {s.get('name')} に source_id がない。data/sources.json(台帳)に足して、その id を書く")
        for i in [ids] if isinstance(ids, str) else ids:
            check(i in ledger, f"questions: 台帳(data/sources.json)に {i} がない({s.get('name')})")
        check((ROOT / s.get("file", "")).is_file(), f"questions: {s.get('file')} がない")
        if s.get("method") == "自動":
            check(s.get("indicator") in indicators, f"questions: 自動取得の指標 {s.get('indicator')} が observations.csv にない")
        else:
            check(bool(s.get("as_of")), f"questions: 手動の取得先 {s.get('name')} に as_of(手元の時点)がない")

if errors:
    print("検算に失敗しました:")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("検算OK")
