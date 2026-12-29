"""データベースの数字と、ページが読む data/*.json の対応表。

build.py がこの表のとおりに JSON を書き出す。Bind は「いちばん新しい値を1つ入れる場所」、
Series は「時点ごとの値がすべて並ぶ場所」。
"""
from dataclasses import dataclass
from typing import Callable

from db import JAPAN


@dataclass
class Bind:
    file: str
    path: tuple        # JSON の中の場所。("id=kiso", "amount") のように、並びの中は キー=値 で探す
    indicator: str
    source: str        # 台帳の id
    unit: str
    area: str = JAPAN


@dataclass
class Series:
    file: str
    path: tuple
    indicator: str
    source: str
    unit: str
    key: str           # 行の中で時点が入っているキー。[年, 値] の並びなら "0"
    field: str         # 値のキー。[年, 値] の並びなら "1"
    period: Callable = str                      # 行の時点 → データベースの時点
    back: Callable = int                        # データベースの時点 → 行の時点


FY = dict(period=lambda y: f"FY{y}", back=lambda p: int(p[2:]))
CITY = {"札幌市": "01100", "仙台市": "04100", "さいたま市": "11100", "千葉市": "12100", "東京23区": "13100", "横浜市": "14100",
        "川崎市": "14130", "相模原市": "14150", "新潟市": "15100", "静岡市": "22100", "浜松市": "22130", "名古屋市": "23100",
        "京都市": "26100", "大阪市": "27100", "堺市": "27140", "神戸市": "28100", "岡山市": "33100", "広島市": "34100",
        "北九州市": "40100", "福岡市": "40130", "熊本市": "43100"}


def area_codes(rows):
    """rent_area.json の地域名 → 全国地方公共団体コード(検査数字なし)。都道府県は北から順に並んでいる。"""
    out, pref = {}, 0
    for r in rows:
        if r["kind"] == "national":
            out[r["name"]] = JAPAN
        elif r["kind"] == "pref":
            pref += 1
            out[r["name"]] = f"{pref:02d}000"
        else:
            out[r["name"]] = CITY[r["name"]]
    return out


def bindings(load):
    """load(ファイル名) は data/ のJSONを返す関数。"""
    b = []
    # 年金: 月額の階級ごとの人数(男女別)と平均額
    for row in load("pension.json"):
        for kind in ("kiso", "kosei"):
            for sex in ("m", "f"):
                b.append(Bind("pension.json", (f"low={row['low']}", f"{kind}_{sex}"), f"nenkin.{kind}.{sex}.{row['low']:02d}", "nenkin_gaikyo", "人"))
    for key, src in (("kiso", "nenkin_gaikyo"), ("kosei", "nenkin_gaikyo"), ("kiso_full", "nenkin_kaitei")):
        b.append(Bind("pension_avg.json", (f"id={key}", "amount"), f"nenkin.{key}.average" if key != "kiso_full" else "nenkin.kiso.full", src, "円"))
    b.append(Series("reserve.json", ("kiso_full", "rows"), "nenkin.kiso.full", "nenkin_kaitei", "円", "fy", "yen", **FY))
    # 家計調査
    for row in load("kakei.json"):
        b.append(Bind("kakei.json", (f"id={row['id']}", "amount"), f"kakei.elderly_single.{row['id']}", "kakei_chosa", "円"))
    b.append(Bind("supports.json", ("id=deficit", "value"), "kakei.elderly_single.deficit", "kakei_chosa", "円"))
    for key, unit in (("repair_avg", "円"), ("own_rate", "%"), ("rent_avg", "円"), ("rent_paying_rate", "%"), ("housing_avg", "円")):
        b.append(Bind("own_home.json", (key,), f"kakei.single65.{key}", "kakei_tanshin", unit))
    # 国民生活基礎調査
    for key, unit in (("pension_only", "%"), ("work_share", "%"), ("savings_avg", "万円"), ("savings_none", "%"), ("hard", "%"), ("very_hard", "%")):
        b.append(Bind("supports.json", (f"id={key}", "value"), f"ktyosa.elderly.{key}", "k_tyosa", unit))
    b.append(Bind("hogo_gap.json", ("savings_have_pct",), "ktyosa.elderly.savings_have", "k_tyosa", "%"))
    for i, row in enumerate(load("hogo_gap.json")["elderly_income_dist"]):
        b.append(Bind("hogo_gap.json", ("elderly_income_dist", f"lo={row['lo']}", "pct"), f"ktyosa.elderly.income.{row['lo']:03d}", "k_tyosa_shotoku", "%"))
    b.append(Bind("hogo_gap.json", ("elderly_median_man",), "ktyosa.elderly.income.median", "k_tyosa_shotoku", "万円"))
    b.append(Bind("hogo_gap.json", ("elderly_mean_man",), "ktyosa.elderly.income.mean", "k_tyosa_shotoku", "万円"))
    b.append(Series("hogo_gap.json", ("poverty",), "ktyosa.poverty", "k_tyosa", "%", "year", "rate"))
    b.append(Series("hogo_gap.json", ("poverty",), "ktyosa.poverty_line", "k_tyosa", "万円", "year", "line_man"))
    b.append(Series("hogo_rate.json", (), "ktyosa.elderly_households_k", "k_tyosa", "千世帯", "year", "all_k"))
    b.append(Series("hogo_rate.json", (), "hihogo.elderly_households_fy", "hihogo_nendo", "世帯", "year", "hogo", **FY))
    # 生活保護の基準
    for key in ("rural", "tokyo"):
        for item in ("living", "rent"):
            b.append(Bind("thresholds.json", (f"id={key}", item), f"hogo.kijun.{key}.{item}", "hogo_kijun", "円"))
    # 家賃(住宅・土地統計調査)
    codes = area_codes(load("rent_area.json"))
    for row in load("rent_area.json"):
        for item in ("rent", "rent_paid", "private_small", "private_small_paid"):
            b.append(Bind("rent_area.json", (f"name={row['name']}", item), f"jutaku.{item}", "jutaku", "円", codes[row["name"]]))
    # 積立金
    for item in ("asset", "gain"):
        b.append(Series("reserve.json", ("history", "rows"), f"gpif.{item}", "gpif", "億円", "fy", item, **FY))
    for key, unit in (("special_account_trillion", "兆円"), ("return_pct", "%"), ("annual_pct_since2001", "%"), ("real_pct_since2001", "%")):
        b.append(Bind("reserve.json", ("latest", key), f"gpif.{key}", "gpif", unit))
    b.append(Bind("reserve.json", ("kiso_full", "raise_pct"), "nenkin.raise", "nenkin_kaitei", "%"))
    b.append(Bind("reserve.json", ("kiso_full", "support_raise_pct"), "nenkin.support_raise", "nenkin_kaitei", "%"))
    for key in ("premium", "tax", "investment", "benefit", "reserve"):
        b.append(Bind("reserve.json", ("flow", key), f"nenkin.shushi.{key}", "nenkin_shushi", "億円"))
    # 政治の成績: 折れ線の並び。part は区切り(途中で基準が変わったもの)
    for chart, s, part, name, src, unit, kw in (
            ("hard", 0, 0, "ktyosa.hard_all", "k_tyosa", "%", {}), ("hard", 1, 0, "zaimu.futan", "futan", "%", FY),
            ("good", 0, 0, "ktyosa.child_poverty.old", "k_tyosa", "%", {}), ("good", 0, 1, "ktyosa.child_poverty", "k_tyosa", "%", {}),
            ("good", 1, 0, "roudou.unemployment", "roudou", "%", {}),
            ("median", 0, 0, "ktyosa.median_real.old", "ktyosa_tedori", "万円", {}), ("median", 0, 1, "ktyosa.median_real", "ktyosa_tedori", "万円", {})):
        b.append(Series("seiseki.json", ("series", chart, "series", s, "parts", part), name, src, unit, "0", "1", **kw))
    for name in ("日本", "米国", "英国", "カナダ", "ドイツ", "フランス", "イタリア"):
        b.append(Bind("seiseki.json", ("rows", "name=国の借金の少なさ", "v", name), f"zaimu.debt.{name}", "zaisei_kankei", "%"))
    for name in ("日本", "米国", "英国", "ドイツ", "フランス"):
        b.append(Bind("seiseki.json", ("rows", "name=税と社会保険料の軽さ", "v", name), f"zaimu.futan_kokusai.{name}", "futan_kokusai", "%"))
    # 法律と道のりのページの、いちばん新しい値
    for law, name, src, unit in (("kashikin", "jicc.over5", "jicc", "万人"), ("sousei", "idou.tokyo_ken", "jumin_ido", "万人"),
                                 ("houjinzei", "houjin.retained", "houjin", "兆円"), ("hatarakikata", "roudou.over60h", "karoshi_hakusho", "%")):
        b.append(Bind("houritsu.json", (f"id={law}", "points", -1, 1), name, src, unit))
    return b
