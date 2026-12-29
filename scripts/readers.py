"""資料の読み取り役。1つの資料につき関数1つ。AIは使わない。

どの関数も get(名前) で資料の文字を受け取り、edition(...) を返す。
読めない・合わないときは例外を出す。その資料だけ Claude の宿題(koushin.py の todo)になり、ページの数字は前のまま残る。

体裁が変わって読めなくなったら:
  1. 新しい資料の文字を tests/fixtures/ に足す
  2. ここの関数を直す(前の資料も読めるままにする)
  3. python scripts/test_readers.py が通ることを確かめる
"""
import html
import re
import unicodedata

from db import JAPAN

JP = r"[^\x00-\x7f]"


def norm(text):
    """全角と半角をそろえ、マイナスの記号を1つにし、日本語の字の間の空きを取る。"""
    text = unicodedata.normalize("NFKC", text).replace("△ ", "-").replace("▲ ", "-").replace("△", "-").replace("▲", "-").replace("−", "-")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    return re.sub(rf"(?<={JP}) (?={JP})", "", text)


def plain(page):
    """HTML から文字だけを取り出す。表のセルの間は空き1つにする。"""
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    page = re.sub(r"\s+", " ", page)
    page = re.sub(r"</(tr|p|li|div|h\d|dd|dt)>", "\n", page)
    page = html.unescape(re.sub(r"<[^>]+>", " ", page))
    return "\n".join(x for x in (re.sub(r"\s+", " ", norm(l)).strip() for l in page.split("\n")) if x)


def n(text):
    text = text.replace(",", "").replace(" ", "")
    return float(text) if "." in text else int(text)


def row(line):
    """1行の中の数字を、左から順に返す。「-」だけのセルは None。"""
    return [None if x == "-" else n(x) for x in re.findall(r"(?<![\d,.])-?\d[\d,]*(?:\.\d+)?|(?<=\s)-(?=\s|$)", line)]


def one(pattern, text, what):
    m = re.search(pattern, text)          # 「.」は改行をまたがない。またぐ所は (?s:.*?) と書く
    if not m:
        raise ValueError(f"「{what}」が見つからない")
    return m


def reiwa(y):
    return 2018 + int(y)


def V(indicator, value, prev=None, period=None, area=JAPAN, table=""):
    return dict(indicator=indicator, value=value, prev=prev, period=period, area=area, table=table)


def edition(period, as_of, values, sums=(), checks=()):
    """checks は (何を比べたか, 左, 右, 許す差)。合わなければ読み違いとして止まる。"""
    for what, a, b, within in checks:
        if abs(a - b) > within:
            raise ValueError(f"検算が合わない: {what}({a:,} と {b:,})")
    for v in values:
        v["period"] = v["period"] or period
    return dict(period=period, as_of=as_of, values=values, sums=list(sums))


# ---------- 年金 ----------

def nenkin_gaikyo(get):
    """厚生年金保険・国民年金事業の概況: 年金月額の階級ごとの人数と、平均額。"""
    text = norm(get("main"))
    year = reiwa(one(r"年金月額階級別老齢年金受給権者数\s*\(令和(\d+)年度末現在\)", text, "参考資料4の時点")[1])
    out, sums, checks = [], [], []

    # 参考資料4: 右端の3列「基礎のみ共済なし・旧国年」
    part = one(r"国民年金 ?男女別年金月額階級別老齢年金受給権者数(?s:(.*?))\n注", text, "参考資料4")[1]
    total = row(one(r"\n合計 (.*)", part, "参考資料4の合計")[1])[-3:]
    bands = [row(l)[-3:] for l in part.split("\n") if len(row(l)) >= 10 and "~" in l]
    if len(bands) != 8:
        raise ValueError(f"参考資料4の階級が8つでない({len(bands)})")
    avg = row(one(r"平均年金月額 (.*)", part, "参考資料4の平均")[1])
    for low, (both, m, f) in enumerate(bands):
        out += [V(f"nenkin.kiso.m.{low:02d}", m, table="参考資料4"), V(f"nenkin.kiso.f.{low:02d}", f, table="参考資料4")]
        checks.append((f"参考資料4 {low}万円の男女計", m + f, both, 0))
    out += [V("nenkin.kiso.average", avg[-3], table="参考資料4"), V("nenkin.kiso.total", total[0], table="参考資料4")]
    sums += [dict(like="nenkin.kiso.m.", total=total[1]), dict(like="nenkin.kiso.f.", total=total[2])]

    # 参考資料3: 数字の頭に空きが入る(「6 ,525」)ので、詰めてから3つに分ける
    part = one(r"厚生年金保険\(第1号\) ?男女別年金月額階級別老齢年金受給権者数(?s:(.*?))\n注", text, "参考資料3")[1]
    def three(s):
        return [n(x) for x in re.findall(r"\d[\d ]{0,3}(?:,\d{3})+|\d \d{2}(?!\d)|\d{1,3}(?![\d,])", re.sub(r" ,", ",", s))]
    total = three(one(r"\n合計(?s:(.*?))\n\D", part + "\n。", "参考資料3の合計")[1].replace("\n", " "))[:3]
    bands = {}
    for l in part.split("\n"):
        m = re.match(r"(30) ?~()(?!\d) ?(.*)|(\d*) ?~ ?(\d+) (.*)", l)
        if m:
            low = int(m[1] or m[4] or 0)
            got = three(m[3] or m[6])
            if len(got) != 3:
                raise ValueError(f"参考資料3の {low}万円の行が読めない: {l}")
            bands[low] = got
    if sorted(bands) != list(range(31)):
        raise ValueError(f"参考資料3の階級が31でない({len(bands)})")
    for low, (both, m, f) in bands.items():
        out += [V(f"nenkin.kosei.m.{low:02d}", m, table="参考資料3"), V(f"nenkin.kosei.f.{low:02d}", f, table="参考資料3")]
        checks.append((f"参考資料3 {low}万円の男女計", m + f, both, 0))
    for low in range(8, 31):    # 基礎だけの人の表は「7万円以上」まで
        out += [V(f"nenkin.kiso.m.{low:02d}", 0, table="参考資料4"), V(f"nenkin.kiso.f.{low:02d}", 0, table="参考資料4")]
    now = row(one(r"\n平均年金月額 (.*)", part, "参考資料3の平均")[1])
    table9 = one(r"表 ?9 ?厚生年金保険\(第1号\) ?受給権者平均年金月額の推移(?s:(.*?))\n注", text, "表9")[1]
    by_year = {int(m[1]): n(m[2]) for m in re.finditer(r"\n(?:令和)?(\d+) ?(?:年度)? ?(1\d\d,\d{3}) ", table9)}
    prev = by_year.get(year - 2019)
    out += [V("nenkin.kosei.average", now[0], prev, table="表9、参考資料3"), V("nenkin.kosei.total", sum(b[0] for b in bands.values()), table="参考資料3")]
    checks.append(("厚生年金の平均が表9と参考資料3で同じ", now[0], by_year.get(year - 2018, 0), 0))
    if len(total) == 3:
        sums += [dict(like="nenkin.kosei.m.", total=total[1]), dict(like="nenkin.kosei.f.", total=total[2])]
    listed = row(one(r"年齢別老齢年金受給権者数及び平均年金月額(?s:.*?)\n合計 (.*)", text, "年齢別の表の合計")[1])[0]
    checks.append(("厚生年金の人数が年齢別の表と同じ", sum(b[0] for b in bands.values()), listed, 0))
    return edition(f"FY{year}", f"令和{year - 2018}年度末", out, sums, checks)


def nenkin_kaitei(get):
    """年金額の改定のお知らせ: 老齢基礎年金の満額と、年金生活者支援給付金の基準額。今年度と前の年度が並んでいる。"""
    text = plain(get("main"))
    y = reiwa(one(r"令和(\d+)年4月分からの年金額等について", text, "改定の年度")[1])
    full = one(r"老齢基礎年金\(満額\)\)(?:※\d)? ([\d,]+)円 ([\d,]+)円", text, "基礎年金の満額")
    sup = one(r"\n老齢年金生活者支援給付金\n([\d,]+)円(?:※\d)?\n([\d,]+)円", text, "給付金の基準額")
    up = one(r"国民年金\(基礎年金\)が([\d.]+)%の(引き上げ|引き下げ)", text, "基礎年金の改定率")
    up2 = one(r"令和\d+年度は令和\d+年度から([\d.]+)%の(増額|減額)改定", text, "給付金の改定率")
    sign = lambda m: float(m[1]) * (1 if m[2] in ("引き上げ", "増額") else -1)
    return edition(f"FY{y}", f"令和{y - 2018}年度", [V("nenkin.kiso.full", n(full[1]), n(full[2])), V("nenkin.support", n(sup[1]), n(sup[2])), V("nenkin.raise", sign(up)), V("nenkin.support_raise", sign(up2))])


def nenkin_shushi(get):
    """公的年金の単年度収支状況: いちばん右の「公的年金制度全体」の列。"""
    text = norm(get("main"))
    y = reiwa(one(r"単年度収支状況\(令和(\d+)", text, "年度")[1])
    last = lambda label, what: row(one(rf"\n{label} (.*)", text, what)[1])[-1]
    v = dict(premium=last("保険料収入", "保険料収入"), benefit=last("給付費", "給付費"),
             tax=last("(?:収 ?|入 ?)?国庫・公経済負担", "国庫・公経済負担"), investment=last(r"運用損益\(.\) ?時価ベース", "運用損益"))
    end = row(one(r"\n年度末積立金\([^)]*\) ?時価ベース (.*)", text, "年度末積立金")[1])[-1]
    start = row(one(r"\n前年度末積立金\(.\) ?時価ベース (.*)", text, "前年度末積立金")[1])[-1]
    diff = row(one(r"年度末積立金の対前年度増減額 ?時価ベース (.*)", text, "増減額")[1])[-1]
    out = [V(f"nenkin.shushi.{k}", x) for k, x in v.items()] + [V("nenkin.shushi.reserve", end)]
    return edition(f"FY{y}", f"令和{y - 2018}年度", out, [dict(like="nenkin.shushi.", note="積立金の増減")], [("積立金の増減", end - start, diff, 1)])


def gpif(get):
    """GPIF 業務概況書: 運用資産額、収益額、収益率、年金特別会計への納付額。"""
    text = norm(get("main"))
    y = int(one(r"GPIF ?(20\d\d) ?年度 ?業務概況書", text, "年度")[1])
    part = one(r"運用資産額への要因分解\n(?s:(.*?))\n\d\d年度末 \d\d年度末", text, "資産額の要因分解")[1]
    steps = [n(x) for l in part.split("\n") if re.fullmatch(r"[-\d, ]+", l) for x in l.split() if x != "0"]
    prev, now = [x for x in steps if x > 500_000][::-1][:2]
    moves = [x for x in steps if x <= 500_000 and x > -500_000]
    m = one(r"\n(-?[\d.]+) (-?[\d.]+)\n% ?年率 ?% ?年率\n収益率\n(-?\d+) ([\d,]+) (\d+) ([\d,]+)\n収益額", text, "収益率と収益額")
    gain = abs(n(m[3])) * 10000 + n(m[4])
    gain = -gain if m[3].startswith("-") else gain
    real = one(r"市場運用開始\(2001年度\)からの年金積立金全体の実質的な運用利回り\n(?s:.{0,60}?)\+?(-?\d\.\d\d)\n", text, "実質的な運用利回り")[1]
    special = one(r"年金特別会計で管理する積立金 ?\(約([\d.]+)兆円\)", text, "特別会計の積立金")[1]
    asset = one(r"年度末時点\n(\d+) ([\d,]+)\n兆億円", text, "年度末の資産額")
    out = [V("gpif.asset", now, prev), V("gpif.gain", gain), V("gpif.cum", n(m[5]) * 10000 + n(m[6])), V("gpif.return_pct", float(m[1])),
           V("gpif.annual_pct_since2001", float(m[2])), V("gpif.real_pct_since2001", float(real)), V("gpif.special_account_trillion", float(special))]
    paid = one(r"年金特別会計に対し、\n(?:(\d+) )?([\d,]+)\n兆?億円\nを納付", text, "年金特別会計への納付額")
    out.append(V("gpif.to_special", n(paid[1] or "0") * 10000 + n(paid[2])))
    return edition(f"FY{y}", f"{y}年度", out, (), [("資産額の2か所", now, n(asset[1]) * 10000 + n(asset[2]), 1), ("前年度末からの増減", prev + sum(moves), now, 5),
                                                ("収益額が増減の内訳にある", 0 if gain in moves else 1, 0, 0)])


# ---------- 家計、暮らし ----------

def kakei_chosa(get):
    """家計調査 結果の概要 表2: 65歳以上の単身無職世帯の家計簿。"""
    text = norm(get("main"))
    m = one(r"表 ?2 ?65歳以上の夫婦のみの無職世帯[^\n]*\n65歳以上の単身無職世帯[^\n]*家計収支 ?-(20\d\d)年-(?s:(.*?))\n\(注\)", text, "表2")
    y, part = int(m[1]), m[2]
    at = lambda label: row(one(rf"\n{label} (.*)", part, label)[1])[2]
    names = dict(food="食料", housing="住居", utilities="光熱・水道", goods="家具・家事用品", clothing="被服及び履物", medical="保健医療",
                 transport="交通・通信", leisure="教養娯楽", tax="非消費支出", social="交際費")
    v = {k: at(label) for k, label in names.items()}
    v["other"] = at("その他の消費支出") - v["social"]
    spend, edu, income = at("消費支出"), at("教育"), at("可処分所得")
    v["deficit"] = -at(r"黒字\[可処分所得-消費支出\]")
    v["published_spend"], v["published_tax"] = spend, v["tax"]
    ten = sum(v[k] for k in names if k not in ("tax", "social")) + v["other"] + v["social"] + edu
    return edition(str(y), f"{y}年平均", [V(f"kakei.elderly_single.{k}", x, table="表2") for k, x in v.items()], [dict(like="kakei.elderly_single.", note="費目の合計")],
                   [("費目の合計と消費支出", ten, spend, 5), ("可処分所得−消費支出", spend - income, v["deficit"], 2)])


def k_tyosa(get):
    """国民生活基礎調査の概況: 03(所得、貯蓄、貧困率、生活意識)と 02(世帯数)。

    3年ごとの大規模調査の年(2022、2025、2028…)だけ、貯蓄と貧困率と母子世帯がある。
    """
    text, house = norm(get("main")), norm(get("setai"))
    y = int(one(r"各種世帯の生活意識\n(20\d\d)\(令和\d+\)年", text, "調査の年")[1])
    big = "貧困率の年次推移" in text
    f1 = lambda pat, what: float(one(pat, text, what)[1])
    table = lambda label: row(one(rf"\n{label} (.*)", text, label)[1])
    k = lambda x: f"ktyosa.elderly.{x}"
    four = r" ([\d.]+)【([\d.]+)】 ([\d.]+) ?【([\d.]+)】"
    a, b = one(r"\n高齢者世帯" + four, text, "高齢者世帯の生活意識"), one(r"\n全世帯" + four, text, "全世帯の生活意識")
    pct = one(r"\(([\d.]+)%【([\d.]+)%】\)\n(?:.*\n){0,3}?高齢者世帯 ", text, "高齢者世帯の「苦しい」")
    allp = one(r"苦しい \(([\d.]+)%【([\d.]+)%】\)", text, "全世帯の「苦しい」")
    child = one(r"\(([\d.]+)%【([\d.]+)%】\)\n(?:.*\n){0,3}?児童のいる世帯 ", text, "子どものいる世帯の「苦しい」")
    out = [V(k("pension_only"), f1(r"100%の世帯」は ?([\d.]+)%", "所得が年金だけの世帯")), V(k("work_share"), f1(r"\n高齢者世帯 100\.0 ([\d.]+) ", "働いて得た所得の割合")),
           V(k("hard"), float(pct[1])), V(k("very_hard"), float(a[1])), V("ktyosa.hard_all", float(allp[1])), V("ktyosa.hard_child", float(child[1]))]
    for m in re.finditer(r"\n\(([\d.]+)%\)\n(20\d\d)\n", text):       # この5年の「苦しい」
        if int(m[2]) != y:
            out.append(V("ktyosa.hard_all", float(m[1]), period=m[2]))
    hh = {}
    for m in re.finditer(r"(?m)^(?:'(\d\d)|(20\d\d))\( ?(?:令和)?(?:元|\d+)\) (.*)$", house):
        yy = int(m[2]) if m[2] else (2000 if int(m[1]) < 80 else 1900) + int(m[1])
        cells = re.findall(r"\d{1,2} \d{3}|\d+\.\d+|\d+", m[3])
        if len(cells) == 12 and " " in cells[7] and yy >= 2007:   # 世帯数の表。割合の表は小数なので除く
            hh.setdefault(yy, n(cells[7]))
    if y not in hh:
        raise ValueError("その年の高齢者世帯数がない")
    out += [V("ktyosa.elderly_households_k", v, period=str(yy), table="02") for yy, v in hh.items()]
    checks = [("大変苦しい+やや苦しい(高齢者)", float(a[1]) + float(a[3]), float(pct[1]), 0.15), ("大変苦しい+やや苦しい(全世帯)", float(b[1]) + float(b[3]), float(allp[1]), 0.15)]
    if big:
        save = one(r"\n1世帯当たり\n((?:\d )?\d+\.\d) ((?:\d )?\d+\.\d) .*\n平均貯蓄額", text, "平均貯蓄額")
        none, have, unknown = table("貯蓄がない")[1], table("貯蓄がある")[1], table("貯蓄の有無不詳")[1]
        checks.append(("貯蓄がない+ある+不詳", none + have + unknown, 100, 0.15))
        out += [V(k("savings_avg"), n(save[2])), V(k("savings_none"), none), V(k("savings_have"), have), V("ktyosa.hard_boshi", f1(r"「母子世帯」が ?([\d.]+)%", "母子世帯の「苦しい」"))]
        # 表11 貧困率: 3年ごと。2018年は旧基準と新基準の2つが並ぶ
        part = one(r"表 ?11 ?貧困率の年次推移(?s:(.*?))\n注", text, "表11")[1]
        years = [int(x) for x in re.findall(r"\b(?:19|20)\d\d\b", part.split("旧基準")[0])]
        at = years.index(2018)
        old, new = years[:at + 1], years[at:]
        for label, ind in (("相対的貧困率", "ktyosa.poverty"), ("子どもの貧困率", "ktyosa.child_poverty"), ("大人が一人", "ktyosa.single_parent_poverty"), (r"貧困線 ?\( ?a/2 ?\)", "ktyosa.poverty_line")):
            got = row(one(rf"\n{label} (.*)", part, label)[1])
            if len(got) != len(years) + 1:
                raise ValueError(f"表11 {label} の数が年の数と合わない")
            if ind != "ktyosa.poverty_line":
                out += [V(ind + ".old", v, period=str(yy)) for yy, v in zip(old, got[:at + 1])]
            out += [V(ind, v, period=str(yy)) for yy, v in zip(new, got[at + 1:])]
    return edition(str(y), f"{y}年調査", out, [dict(like="ktyosa.", note="割合の合計")], checks)


def hogo_kijun(get):
    """生活保護の基準額: 68歳の一人暮らし。例として公表されている額と同じ足し方で計算する。

    第1類(65〜69歳) + 第2類(1人) + 特例加算 + 経過的加算 + 冬季加算の月割り(1,100円)。
    2026年10月の公表例(東京都区部等 77,980円、地方郡部等 69,950円)と一致することを確かめた。
    """
    text = norm(get("main"))
    y, mon = map(int, one(r"生活扶助基準額の算出方法\(令和(\d+)年(\d+)月\)", text, "時点").groups())
    rows = [row(l) for l in text.split("\n") if l.startswith("65~69 ")]
    first, extra = rows[0][2:8], rows[1][2:8]
    second = row(one(r"\n1人 ((?:\d\d,\d{3} ?){6})", text, "第2類 1人")[1])
    plus = n(one(r"特例加算\(1人当たり月額([\d,]+)\)", text, "特例加算")[1])
    rent = row(one(r"\n基準額 (\d\d,\d{3}) \d\d,\d{3} \d\d,\d{3}\n", text, "住宅扶助")[1])[0]
    total = lambda i: first[i] + second[i] + plus + extra[i] + 1100
    if not all(20000 < x < 60000 for x in first + second):
        raise ValueError("基準額の表が想定と違う")
    return edition(f"{reiwa(y)}-{mon:02d}", f"令和{y}年{mon}月", [V("hogo.kijun.tokyo.living", total(0)), V("hogo.kijun.rural.living", total(5)), V("hogo.kijun.tokyo.rent", rent)])


def hihogo(get):
    """被保護者調査の月次概数。前の月と前の年の同じ月の数字も載っている。"""
    from fetch_hihogosya import parse
    text = get("main")
    households, share, single = parse(text)
    m = one(r"被保護者調査\(令和(\d+)年(\d+)月分概数\)", norm(text), "時点")
    y, mon = reiwa(m[1]), int(m[2])
    return edition(f"{y}-{mon:02d}", f"令和{y - 2018}年{mon}月(概数)", [V("hihogo.elderly_households", households), V("hihogo.elderly_share", share), V("hihogo.elderly_single_households", single)])


# ---------- 国のお金、人口、仕事 ----------

def futan(get):
    """国民負担率の推移: 実績の年度だけを取る(見込みと見通しは取らない)。"""
    text = norm(get("main"))
    last = reiwa(one(r"令和(\d+)年度までは実績", text, "実績の範囲")[1])
    out = []
    for l in text.split("\n"):
        m = re.match(r"(?:昭和|平成|令和)?(?:元|\d+) ((?:19|20)\d\d) (.*)", l)
        if m and 1980 <= int(m[1]) <= last:
            r = row(m[2])
            if abs(r[3] + r[4] - r[5]) > 0.15:
                raise ValueError(f"{m[1]}年度の租税負担と社会保障負担の合計が合わない")
            out.append(V("zaimu.futan", r[5], period=f"FY{m[1]}"))
    if len(out) != last - 1979:
        raise ValueError("年度が抜けている")
    return edition(f"FY{last}", f"{last}年度", out, [dict(like="zaimu.", note="租税+社会保障")])


def zaisei_kankei(get):
    """日本の財政関係資料: 国の借金の国際比較(対GDP比、7か国)。"""
    text = norm(get("main"))
    part = one(r"債務残高の国際比較\(対GDP比\)(?s:(.*?))World Economic Outlook", text, "国際比較の表")[1]
    y = int(one(r"数値は令和\d+年\((20\d\d)年\)", part, "比べる年")[1])
    years = [int(x) for x in re.findall(r"\((20\d\d)\)", part)]
    i = years.index(y)
    out = []
    for name in ("日本", "米国", "英国", "ドイツ", "フランス", "イタリア", "カナダ"):
        got = row(one(rf"\n{name} ((?:\d+\.\d ?){{10,}})", part, name)[1])
        if len(got) != len(years):
            raise ValueError(f"{name} の数が年の数と合わない")
        out += [V(f"zaimu.debt.{name}", got[i], period=str(y)), V(f"zaimu.debt.{name}", got[i - 1], period=str(y - 1))]
    top = float(one(r"日本 ([\d.]+)%", part, "順位表の日本")[1])
    return edition(str(y), f"{y}年", out, [dict(like="zaimu.debt.", note="順位表")], [("順位表の日本と推移の表", top, out[0]["value"], 0)])


def jinkou(get):
    """人口動態統計(確定数): 合計特殊出生率と出生数。"""
    text = norm(get("main"))
    m = re.findall(r"令和(\d+)年 ([\d.]+)万人 ?=", text)
    if len(m) != 2:
        raise ValueError("出生数の2年分が見つからない")
    (y0, b0), (y1, b1) = m
    rates = [float(x) for x in re.findall(r"(?m)^(\d\.\d\d)$", one(r"15~49歳女性人口における(?s:(.*))", text, "出生数の要因")[1])][:2]
    y = reiwa(y1)
    line = one(r"母の年齢 ([\d. ]+)", text, "年齢別の表")[1].split()
    return edition(str(y), f"{y}年", [V("jinkou.tfr", rates[1]), V("jinkou.tfr", rates[0], period=str(y - 1)), V("jinkou.births_man", float(b1)), V("jinkou.births_man", float(b0), period=str(y - 1))],
                   [dict(like="jinkou.", note="2つの表")], [("出生率の2つの表", rates[1], float(line[-1]), 0)])


def roudou(get):
    """完全失業率(年平均)。労働政策研究・研修機構の一覧から。"""
    text = plain(get("main"))
    got = [(m[1], n(m[2]), float(m[3])) for m in re.finditer(r"(?m)^(20\d\d)年 (\d{2,3}) (\d\.\d) \d\.\d \d\.\d -?\d+\.\d$", text)]
    if not got:
        raise ValueError("年平均の行が見つからない")
    return edition(got[-1][0], f"{got[-1][0]}年", [V("roudou.unemployment", r, period=y) for y, _, r in got])


def jumin_ido(get):
    """住民基本台帳人口移動報告: 東京圏の転入超過(日本人)。"""
    text = norm(get("main"))
    part = one(r"表 ?2 ?3大都市圏の転入者数、転出者数及び転入超過数の推移\(日本人移動者\)(?s:(.*?))\n名古屋圏", text, "表2")[1]
    years = re.findall(r"(20\d\d)年", part.split("\n区分")[1].split("\n")[0])
    part = part[part.index("東京圏"):]
    a, b, c = (row(one(rf"\n{k} (.*)", part, k)[1]) for k in ("転入者数", "転出者数", "転入超過数"))
    if not len(years) == len(a) == len(b) == len(c):
        raise ValueError("年の数と合わない")
    checks = [(f"{y}年の転入−転出", p - q, r, 0) for y, p, q, r in zip(years, a, b, c)]
    return edition(years[-1], f"{years[-1]}年", [V("idou.tokyo_ken", round(r / 1e4, 1), period=y) for y, r in zip(years, c)], [dict(like="idou.", note="転入−転出")], checks)


def kyuka(get):
    """就労条件総合調査: 有給休暇の取得率。"""
    text = norm(get("main")).replace("\n", "")
    m = one(r"令和\d+\((20\d\d)\)年1年間に企業が付与した年次有給休暇日数.*?取得率は([\d.]+)% ?\(同 ?([\d.]+)%\)", text, "取得率")
    return edition(m[1], f"{m[1]}年", [V("roudou.kyuka", float(m[2]), float(m[3]))])


def karoshi_hakusho(get):
    """過労死等防止対策白書 概要版: 週40時間以上働く人のうち週60時間以上の割合と、心の病気の労災の件数。"""
    text = norm(get("main")).replace("\n", "")
    m = one(r"令和(\d+)年は([\d.]+)%と令和\d+年から([\d.]+)ポイント(減少|増加)", text, "週60時間以上の割合")
    now, diff = float(m[2]), float(m[3])
    w = one(r"精神障害は、[^。]*?前年度より([\d,]+)件(増加|減少)\(令和(\d+)年度:([\d,]+)件\)", text, "精神障害の労災支給決定件数")
    a, b = n(w[4]), n(w[1])
    return edition(str(reiwa(m[1])), f"{reiwa(m[1])}年", [V("roudou.over60h", now, round(now + diff if m[4] == "減少" else now - diff, 1)),
                                                          V("karoshi.seishin", a, a - b if w[2] == "増加" else a + b, period=f"FY{reiwa(w[3])}")])


def taiki(get):
    """保育所等関連状況取りまとめ: 待機児童数。"""
    text = plain(get("main"))
    y = reiwa(one(r"保育所等関連状況取りまとめ ?\(令和(\d+)年4月1日\)", text, "時点")[1])
    m = one(r"待機児童数は([\d,]+)人で前年比([\d,]+)人の(増加|減少)", text, "待機児童数")
    now, diff = n(m[1]), n(m[2])
    return edition(str(y), f"{y}年4月", [V("cfa.taiki", now, now - diff if m[3] == "増加" else now + diff)])


def seitou(get):
    """政党交付金の交付決定: 自民党の割合。"""
    text = norm(get("main"))
    y = reiwa(one(r"令和(\d+)年分交付決定額", text, "年")[1])
    r = row(one(r"\n自由民主党\n(.*)", text, "自民党の行")[1])
    yen = n(one(r"\n自由民主党 ([\d,]+),000円", text, "自民党の交付額")[1])
    return edition(str(y), f"{y}年分", [V("seitou.jimin_share", r[1], r[3]), V("seitou.jimin_sen_yen", r[0], r[2])], (), [("交付額の2つの表", yen, r[0], 0)])


def jicc(get):
    """日本信用情報機構の月ごとの統計: 無担保無保証の借り入れが5件以上ある人(万人)。金融庁の資料の元の数字。"""
    text = norm(get("main"))
    part = text[one(r"残高がある者の借入件数毎の登録状況\(無担保無保証\)", text, "無担保無保証の表").start():]
    y = int(one(r"(20\d\d)年", part, "表の年")[1])
    # 年度の前半と後半で表が分かれていることも、1つの表に12か月並ぶこともある
    now, step = [], []
    for m in re.finditer(r"\n5件以上借入\n登録人数 (.*)\n前月差 (.*)", part):
        now += row(m[1])
        step += row(m[2].replace("- ", "-"))
    if not now or len(now) != len(step) or len(now) > 12:
        raise ValueError("5件以上の行の数が、月の数と合わない")
    out, prev = [], round(now[0] - step[0], 1)
    for i, v in enumerate(now):
        if abs(prev + step[i] - v) > 0.15:
            raise ValueError("前月差と合わない")
        prev = v
        out.append(V("jicc.over5", v, period=f"{y + (i + 3) // 12}-{(i + 3) % 12 + 1:02d}"))
    last = out[-1]["period"]
    return edition(last, f"{last[:4]}年{int(last[5:])}月", out, [dict(like="jicc.", note="前の月との差")])


def kyushoku(get):
    """学校給食費の負担軽減: 国が支える額(小学校、完全給食、1人1か月)。"""
    text = plain(get("main"))
    return edition("現行", "", [V("kyushoku.kuni", n(one(r"完全給食 ?(?:\n?\([^)]*\))?\n? ?([\d,]+)円", text, "完全給食の基準額")[1]))])


READERS = {f.__name__: f for f in (nenkin_gaikyo, nenkin_kaitei, nenkin_shushi, gpif, kakei_chosa, k_tyosa, hogo_kijun, hihogo, futan, zaisei_kankei,
                                   jinkou, roudou, jumin_ido, kyuka, karoshi_hakusho, taiki, seitou, jicc, kyushoku)}
