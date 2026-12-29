"""ページごとの結論が、今の数字で成り立つかを確かめる。

1つの結論につき1つの条件。前は成り立っていたのに成り立たなくなったら、koushin.py が止める。
Claude が元の資料で数字を確かめ、ページの文章とここの条件を直してから出す。
新しい問いのページを足すときは、ここに結論の条件を1つ以上足す。
"""


def _all_past(v, name, years, test):
    past = v["past"][name]
    return all(test(v[name], next(x for p, x in past.items() if p.replace("FY", "") == str(y))) for y in years)


RULES = [
    # (ページ, 結論, 条件)
    ("nenkin", "基礎年金だけでは、持ち家でも暮らしの費用に足りない", lambda v: v["gap_own"] > 0),
    ("nenkin", "厚生年金の平均でも、民間の賃貸だと足りない", lambda v: v["gap_private"] > 0),
    ("hogo", "生活保護を受ける高齢者世帯は、年収100万円未満の高齢者世帯の半分に届かない", lambda v: v["hogo_fy"] / v["under100"] < 0.5),
    ("tsumitate", "給付のほとんど(9割以上)は、その年の保険料と税金でまかなえている", lambda v: (v["premium"] + v["tax"]) / v["benefit"] >= 0.9),
    ("tsumitate", "積立金は、2年分より多く10年分より少ない予備", lambda v: 2 < v["gpif_asset"] / v["benefit"] < 10),
    ("seiken", "生活が苦しい世帯が半分を超えている", lambda v: v["hard"] > 50),
    ("seiseki", "負担は、1985年、1995年、2005年、2015年のどこから見ても重い", lambda v: _all_past(v, "futan", (1985, 1995, 2005, 2015), lambda now, old: now > old * 1.05)),
    ("seiseki", "苦しい世帯は、比べる年で増えたとも減ったとも言える", lambda v: v["past"]["hard"]["1995"] * 1.05 < v["hard"] < v["past"]["hard"]["2015"] * 0.95),
    ("seiseki", "失業率は、1985年とほぼ同じ水準", lambda v: abs(v["unemp"] / v["past"]["unemp"]["1985"] - 1) <= 0.051),
    ("seiseki", "子どもの貧困率は、1985年とほぼ同じ水準", lambda v: abs(v["child"] / v["past"]["child"]["1985"] - 1) <= 0.051),
    ("seiseki", "出生率は、過去最低", lambda v: v["tfr"] <= v["tfr_prev"]),
    ("houritsu", "東京圏への転入超過が続いている", lambda v: v["tokyo"] > 0),
    ("houritsu", "会社にたまった利益は、2015年度より多い", lambda v: v["retained"] > 377.9),
    ("houritsu", "長く働く人の割合は、2018年より少ない", lambda v: v["over60h"] < 11.6),
    ("houritsu", "5件以上借りている人は、2007年の2割より少ない", lambda v: v["over5"] < 171 * 0.2),
    ("michinori", "待機児童は、いちばん多かった2017年の2割より少ない", lambda v: v["taiki"] < 26081 * 0.2),
]


# 数字がこれより大きく動いたら、公開の前に Claude が元の資料で確かめる。(指標の頭, 種類, 幅)。上から順に、最初に合ったものを使う。
#   点: 割合の差(ポイント)   率: 前の値に対する割合(%)   なし: 止めない(毎年大きく動くのが普通の数字)
LIMITS = [
    ("nenkin.kiso.m.", "なし", 0), ("nenkin.kiso.f.", "なし", 0), ("nenkin.kosei.m.", "なし", 0), ("nenkin.kosei.f.", "なし", 0),   # 階級ごとの人数は、合計と平均で見る
    ("gpif.gain", "なし", 0), ("gpif.return_pct", "なし", 0), ("gpif.cum", "率", 40), ("gpif.asset", "率", 25), ("gpif.to_special", "なし", 0), ("gpif.", "点", 3),
    ("nenkin.shushi.investment", "なし", 0), ("nenkin.raise", "点", 3), ("nenkin.support_raise", "点", 3), ("nenkin.", "率", 10),
    ("kakei.elderly_single.published_spend", "率", 10), ("kakei.elderly_single.deficit", "率", 30), ("kakei.single65.own_rate", "点", 5), ("kakei.single65.rent_paying_rate", "点", 5), ("kakei.", "率", 25),
    ("ktyosa.hard", "点", 10), ("ktyosa.elderly.hard", "点", 10), ("ktyosa.elderly.very_hard", "点", 8), ("ktyosa.elderly_households_k", "率", 10), ("ktyosa.elderly.savings_avg", "率", 15),
    ("ktyosa.elderly.income.median", "率", 15), ("ktyosa.elderly.income.mean", "率", 15), ("ktyosa.median_real", "率", 10), ("ktyosa.poverty_line", "率", 15), ("ktyosa.child_poverty", "点", 3), ("ktyosa.poverty", "点", 3), ("ktyosa.", "点", 5),
    ("hihogo.elderly_share", "点", 2), ("hihogo.", "率", 3), ("hogo.", "率", 10), ("jutaku.", "率", 25),
    ("zaimu.debt.", "点", 20), ("zaimu.", "点", 3), ("jinkou.tfr", "率", 10), ("jinkou.", "率", 10), ("roudou.unemployment", "点", 1), ("roudou.", "点", 5),
    ("idou.", "率", 35), ("cfa.", "率", 30), ("seitou.jimin_share", "点", 10), ("seitou.", "率", 40), ("karoshi.", "率", 25), ("jicc.", "率", 15), ("houjin.", "率", 15), ("kyushoku.", "率", 0),
]


def big(indicator, old, new):
    """大きく動いたら、その説明を返す。"""
    kind, width = next((k, w) for head, k, w in LIMITS if indicator.startswith(head))
    if kind == "なし" or old == new:
        return None
    move = abs(new - old) if kind == "点" else abs(new / old - 1) * 100 if old else 100
    return f"{old:,} → {new:,}({'差' if kind == '点' else '動き'} {move:.1f}{'ポイント' if kind == '点' else '%'}、目安 {width}{'ポイント' if kind == '点' else '%'})" if move > width else None


def judge(v):
    return {(page, text): bool(rule(v)) for page, text, rule in RULES}
