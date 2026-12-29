"""ページごとの結論が、今の数字で成り立つかを確かめる。

1つの結論につき1つの条件。前は成り立っていたのに成り立たなくなったら、門番(gate.py)が止めて人に見てもらう。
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
    ("tsumitate", "給付のほとんど(9割以上)は、その年の保険料と税金でまかなえている", lambda v: (v["flow_premium"] + v["flow_tax"]) / v["flow_benefit"] >= 0.9),
    ("tsumitate", "積立金は、2年分より多く10年分より少ない予備", lambda v: 2 < v["gpif_asset"] / v["flow_benefit"] < 10),
    ("seiken", "生活が苦しい世帯が半分を超えている", lambda v: v["hard"] > 50),
    ("seiseki", "負担は、1985年、1995年、2005年、2015年のどこから見ても重い", lambda v: _all_past(v, "futan", (1985, 1995, 2005, 2015), lambda now, old: now > old * 1.05)),
    ("seiseki", "苦しい世帯は、比べる年で増えたとも減ったとも言える", lambda v: v["past"]["hard"]["1995"] * 1.05 < v["hard"] < v["past"]["hard"]["2015"] * 0.95),
    ("seiseki", "失業率は、1985年とほぼ同じ水準", lambda v: abs(v["unemp"] / v["past"]["unemp"]["1985"] - 1) <= 0.051),
    ("seiseki", "子どもの貧困率は、1985年とほぼ同じ水準", lambda v: abs(v["child"] / v["past"]["child"]["1985"] - 1) <= 0.051),
    ("seiseki", "出生率は、過去最低", lambda v: v["birth_prev"] is None or v["birth"] < v["birth_prev"]),
    ("houritsu", "東京圏への転入超過が続いている", lambda v: v["tokyo"] > 0),
    ("houritsu", "会社にたまった利益は、2015年度より多い", lambda v: v["retained"] > 377.9),
    ("houritsu", "長く働く人の割合は、2018年より少ない", lambda v: v["over60h"] < 11.6),
    ("houritsu", "5件以上借りている人は、2007年の2割より少ない", lambda v: v["over5"] < 171 * 0.2),
    ("michinori", "待機児童は、いちばん多かった2017年の2割より少ない", lambda v: v["taiki"] < 26081 * 0.2),
]


def judge(v):
    return {(page, text): bool(rule(v)) for page, text, rule in RULES}
