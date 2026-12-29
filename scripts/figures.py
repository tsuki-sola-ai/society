"""文章の中で使う数字と、結論が成り立つかの判定に使う数字を、データベースから計算する。"""
import re

from db import JAPAN, num, series

FMT = {
    "man1": lambda v: f"{v / 1e4:.1f}",          # 円 → 5.6(万円)
    "man0": lambda v: f"{round(v / 1e4):,}",     # 円・世帯 → 91(万)
    "f1": lambda v: f"{v:.1f}",
    "f0": lambda v: f"{v:.0f}",
    "comma": lambda v: f"{v:,.0f}",
    "raw": str,
}


def compute(obs, sources):
    v = {}

    def at(name, indicator, source, area=JAPAN):
        row = obs.get((indicator, area, sources[source]["period"]))
        v[name] = num(row["value"]) if row else None

    def latest(name, indicator):
        s = series(obs, indicator)
        v[name], v[name + "_y"] = s[-1][1], s[-1][0].replace("FY", "")
        v[name + "_prev"] = s[-2][1] if len(s) > 1 else None

    at("kiso_avg", "nenkin.kiso.average", "nenkin_gaikyo")
    at("kosei_avg", "nenkin.kosei.average", "nenkin_gaikyo")
    items = {k[0].rsplit(".", 1)[1]: num(r["value"]) for k, r in obs.items() if k[0].startswith("kakei.elderly_single.") and k[2] == sources["kakei_chosa"]["period"]}
    spend = sum(x for k, x in items.items() if k not in ("deficit", "published_spend", "published_tax"))
    base = spend - items["housing"]                     # 住まい以外の支出(税金と保険料を含む)
    for k in ("repair_avg", "own_rate"):
        at(k, f"kakei.single65.{k}", "kakei_tanshin")
    own = v["repair_avg"] / v["own_rate"] * 100
    at("rent_private", "jutaku.rent.private", "jutaku_yachin")
    v.update(base=base, own_cost=own, gap_own=base + own - v["kiso_avg"], gap_private=base + v["rent_private"] - v["kosei_avg"],
             gap_own_kosei=base + own - v["kosei_avg"])
    # 生活保護に届いているか
    y = sources["k_tyosa_shotoku"]["period"]
    house = obs[("ktyosa.elderly_households_k", JAPAN, y)]
    low = sum(num(obs[(f"ktyosa.elderly.income.{lo:03d}", JAPAN, y)]["value"]) for lo in (0, 50))
    v["under100"] = num(house["value"]) * 1000 * low / 100
    hogo = obs.get(("hihogo.elderly_households_fy", JAPAN, "FY" + y))
    v["hogo_fy"] = num(hogo["value"]) if hogo else None
    # 積立金
    at("gpif_asset", "gpif.asset", "gpif")
    for k in ("premium", "tax", "benefit", "to_special_account"):
        at("flow_" + k, f"nenkin.shushi.{k}", "nenkin_shushi")
    # 暮らしと負担
    for name, ind in (("hard", "ktyosa.hard_all"), ("futan", "zaimu.futan"), ("unemp", "roudou.unemployment"), ("child", "ktyosa.child_poverty"),
                      ("poverty", "ktyosa.poverty"), ("birth", "jinkou.tfr"), ("births", "jinkou.births_man"), ("taiki", "cfa.taiki"), ("kyuka", "roudou.kyuka"),
                      ("single_parent", "ktyosa.single_parent_poverty"), ("hard_child", "ktyosa.hard_child"), ("hard_boshi", "ktyosa.hard_boshi"),
                      ("retained", "houjin.retained"), ("tokyo", "idou.tokyo_ken"), ("over60h", "roudou.over60h"), ("over5", "jicc.over5"),
                      ("seitou", "seitou.jimin_share"), ("seishin", "karoshi.seishin")):
        latest(name, ind)
    v["child_in"] = 100 / v["child"]
    v["past"] = {n: dict(series(obs, i)) for n, i in (("hard", "ktyosa.hard_all"), ("futan", "zaimu.futan"), ("unemp", "roudou.unemployment"), ("child", "ktyosa.child_poverty.old"))}
    return v


def fill(text, v):
    """「月{kiso_avg:man1}万円」のような型に、数字を入れる。"""
    return re.sub(r"\{(\w+)(?::(\w+))?\}", lambda m: FMT[m[2] or "raw"](v[m[1]]), text)
