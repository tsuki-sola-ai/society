"""文章の中で使う数字と、結論が成り立つかの判定に使う数字を、データベースから計算する。"""
import re

from db import JAPAN, last, num, series

FMT = {
    "man1": lambda v: f"{v / 1e4:.1f}",          # 円 → 5.6(万円)
    "man0": lambda v: f"{round(v / 1e4):,}",     # 円・世帯 → 91(万)
    "f1": lambda v: f"{v:.1f}",
    "f0": lambda v: f"{v:.0f}",
    "comma": lambda v: f"{v:,.0f}",
    "raw": str,
}
# 文章に出てくる指標。名前、名前_y(その年)、名前_prev(1つ前の値)で使える
NAMES = dict(hard="ktyosa.hard_all", hard_child="ktyosa.hard_child", hard_boshi="ktyosa.hard_boshi", futan="zaimu.futan", unemp="roudou.unemployment", child="ktyosa.child_poverty",
             poverty="ktyosa.poverty", single_parent="ktyosa.single_parent_poverty", tfr="jinkou.tfr", births="jinkou.births_man", taiki="cfa.taiki", kyuka="roudou.kyuka",
             retained="houjin.retained", tokyo="idou.tokyo_ken", over60h="roudou.over60h", over5="jicc.over5", seitou="seitou.jimin_share", seishin="karoshi.seishin",
             support="nenkin.support", kiso_full="nenkin.kiso.full", kyushoku="kyushoku.kuni", kiso_avg="nenkin.kiso.average", kosei_avg="nenkin.kosei.average",
             gpif_asset="gpif.asset", premium="nenkin.shushi.premium", tax="nenkin.shushi.tax", benefit="nenkin.shushi.benefit", repair_avg="kakei.single65.repair_avg",
             own_rate="kakei.single65.own_rate", rent_private="jutaku.rent.private", kj_tokyo="hogo.kijun.tokyo.living", kj_rural="hogo.kijun.rural.living", kj_rent="hogo.kijun.tokyo.rent")


def compute(obs, sources):
    v = {}
    for name, ind in NAMES.items():
        s = series(obs, ind)
        if s:
            v[name], v[name + "_y"] = s[-1][1], re.sub(r"^FY|-\d\d$", "", s[-1][0])
            v[name + "_prev"] = s[-2][1] if len(s) > 1 else None
    # 家計簿から、住まい以外の支出(税金と保険料を含む)と、持ち家の修繕費
    items = {k: last(obs, f"kakei.elderly_single.{k}")[1] for k in ("food", "utilities", "transport", "medical", "goods", "clothing", "tax", "leisure", "social", "other")}
    base, own = sum(items.values()), v["repair_avg"] / v["own_rate"] * 100
    v.update(base=base, own_cost=own, gap_own=base + own - v["kiso_avg"], gap_private=base + v["rent_private"] - v["kosei_avg"], gap_own_kosei=base + own - v["kosei_avg"])
    # 生活保護に届いているか
    y = last(obs, "ktyosa.elderly.income.median")[0]
    low = sum(num(obs[(f"ktyosa.elderly.income.{lo:03d}", JAPAN, y)]["value"]) for lo in (0, 50))
    v["under100"] = num(obs[("ktyosa.elderly_households_k", JAPAN, y)]["value"]) * 1000 * low / 100
    v["hogo_fy"] = num(obs[("hihogo.elderly_households_fy", JAPAN, "FY" + y)]["value"])
    v["child_in"] = 100 / v["child"]
    v["past"] = {n: {k.replace("FY", ""): x for k, x in series(obs, i)} for n, i in (("hard", "ktyosa.hard_all"), ("futan", "zaimu.futan"), ("unemp", "roudou.unemployment"), ("child", "ktyosa.child_poverty.old"))}
    # 向きの言葉。数字が動いたら、言葉も一緒に替わる
    diff, peak = v["taiki"] - v["taiki_prev"], max(x for _, x in series(obs, "cfa.taiki"))
    v["taiki_move"] = "減った" if diff < 0 else "増えた"
    v["taiki_text"] = f"{v['taiki']:,}人まで減った" if diff < 0 else f"{v['taiki']:,}人。前の年より{diff:,}人増えたが、いちばん多い時の約{v['taiki'] / peak * 10:.0f}割"
    v["tokyo_floor"] = int(v["tokyo"])
    # 出典の時点と住所。as_台帳のid、y_(西暦)、p_(前の年)、rn_(次の年の令和)、r_(令和)、url_ で使える
    for i, src in sources.items():
        y = re.search(r"\d{4}", src.get("period", ""))
        v.update({f"as_{i}": src["as_of"], f"url_{i}": src["url"]})
        if y:
            v.update({f"y_{i}": y[0], f"r_{i}": str(int(y[0]) - 2018), f"p_{i}": str(int(y[0]) - 1), f"rn_{i}": str(int(y[0]) - 2017)})
    v["Yb"] = last(obs, "ktyosa.elderly.savings_avg")[0]      # 貯蓄と貧困率のある、3年ごとの大規模調査の年
    v["yb"] = v["Yb"][2:]
    return v


def fill(text, v):
    """「月{kiso_avg:man1}万円」のような型に、数字を入れる。"""
    return re.sub(r"\{(\w+)(?::(\w+))?\}", lambda m: FMT[m[2] or "raw"](v[m[1]]), text)
