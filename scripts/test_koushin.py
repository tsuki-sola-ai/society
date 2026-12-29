#!/usr/bin/env python3
"""読み取り役、検算、門番の試験。ネットワークは使わない。tests/fixtures/ の本物の資料の文字を読む。

  python scripts/test_koushin.py
"""
import copy
import datetime
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
FIX = HERE / "tests" / "fixtures"
sys.path.insert(0, str(HERE / "scripts"))
import conclusions
import db
import look
import readers

# (読み取り役, 資料, 時点, 必ずこの値になるもの)
WANT = [
    ("nenkin_gaikyo", "nenkin_gaikyo_2024", "FY2024", {"nenkin.kosei.average": 150289, "nenkin.kiso.average": 54412, "nenkin.kosei.total": 16085696}),
    ("nenkin_gaikyo", "nenkin_gaikyo_2025", "FY2025", {"nenkin.kosei.average": 154001, "nenkin.kiso.average": 55714, "nenkin.kiso.m.06": 263396}),
    ("nenkin_kaitei", "nenkin_kaitei_2026", "FY2026", {"nenkin.kiso.full": 70608, "nenkin.support": 5620, "nenkin.raise": 1.9}),
    ("nenkin_shushi", "nenkin_shushi_2024", "FY2024", {"nenkin.shushi.premium": 431253, "nenkin.shushi.tax": 120987, "nenkin.shushi.benefit": 553401}),
    ("gpif", "gpif_2025", "FY2025", {"gpif.asset": 2936437, "gpif.gain": 413995, "gpif.cum": 1969306, "gpif.to_special": 7034}),
    ("kakei_chosa", "kakei_chosa_2025", "2025", {"kakei.elderly_single.food": 42545, "kakei.elderly_single.deficit": 29980}),
    ("kakei_chosa", "kakei_chosa_2024", "2024", {"kakei.elderly_single.published_spend": 149286}),
    ("k_tyosa", "k_tyosa_2025", "2025", {"ktyosa.hard_all": 55.4, "ktyosa.elderly.hard": 52.1, "ktyosa.elderly_households_k": 17546, "ktyosa.elderly.savings_avg": 1647.6}),
    ("k_tyosa", "k_tyosa_2024", "2024", {"ktyosa.hard_all": 58.9, "ktyosa.elderly.hard": 55.8, "ktyosa.elderly_households_k": 17207}),
    ("hogo_kijun", "hogo_kijun_2026", "2026-10", {"hogo.kijun.tokyo.living": 77980, "hogo.kijun.rural.living": 69950}),
    ("futan", "futan_2024", "FY2024", {"zaimu.futan": 46.7}), ("futan", "futan_2023", "FY2023", {"zaimu.futan": 46.1}),
    ("zaisei_kankei", "zaisei_kankei_202604", "2024", {"zaimu.debt.日本": 214.5}), ("zaisei_kankei", "zaisei_kankei_202510", "2023", {"zaimu.debt.日本": 240.0}),
    ("jinkou", "jinkou_2025", "2025", {"jinkou.tfr": 1.14, "jinkou.births_man": 67.1}), ("roudou", "roudou_2025", "2025", {"roudou.unemployment": 2.5}),
    ("jumin_ido", "jumin_ido_2025", "2025", {"idou.tokyo_ken": 11.3}), ("kyuka", "kyuka_2025", "2025", {"roudou.kyuka": 68.5}), ("kyuka", "kyuka_2024", "2024", {"roudou.kyuka": 66.9}),
    ("karoshi_hakusho", "karoshi_hakusho_2025", "2025", {"roudou.over60h": 7.7}), ("taiki", "taiki_2026", "2026", {"cfa.taiki": 2435}), ("taiki", "taiki_2025", "2025", {"cfa.taiki": 2254}),
    ("seitou", "seitou_2026", "2026", {"seitou.jimin_share": 48.72}), ("jicc", "jicc_2026-03", "2026-03", {"jicc.over5": 15.3}), ("kyushoku", "kyushoku_2026", "現行", {"kyushoku.kuni": 5200}),
    ("hihogo", "hihogo_2026-09", "2026-09", {"hihogo.elderly_households": 899609, "hihogo.elderly_share": 55.1}),
]


def text(name):
    return lambda part: (FIX / (name + ("" if part == "main" else "." + part) + ".txt")).read_text(encoding="utf-8")


def read_all():
    for reader, name, period, want in WANT:
        ed = readers.READERS[reader](text(name))
        got = {v["indicator"]: v["value"] for v in ed["values"] if v["period"] in (period, "FY" + period)}
        assert ed["period"] == period, (name, ed["period"])
        for k, x in want.items():
            assert got.get(k) == x, (name, k, got.get(k), x)
    missing = {i for i, s in db.load_sources().items() if s["who"] == "program" and "compute" not in s["look"]} - {w[0] for w in WANT}
    assert not missing, f"試験用の資料がない読み取り役: {missing}"
    print(f"読み取り: {len(WANT)}つの資料を正しく読めた")


class Fake(look.Web):
    """決めた住所だけに答える、にせのネットワーク。"""

    def __init__(self, pages):
        self.pages = pages

    def text(self, url, pages=60):
        for k, v in self.pages.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v
        raise ValueError("資料がない: " + url)

    html = text

    def exists(self, url):
        return any(k in url for k in self.pages)


def flow():
    """同じ版、形の違う版、大きく動いた版、過去の値の直しを、写しの上で流す。"""
    import koushin
    day, taiki = datetime.date(2026, 12, 29), text("taiki_2026")("main")
    keep = {}
    tmp = Path(tempfile.mkdtemp())
    try:
        for d in ("data", "scripts"):
            shutil.copytree(HERE / d, tmp / d)
        for p in HERE.glob("**/*.html"):
            (tmp / p.relative_to(HERE)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(p, tmp / p.relative_to(HERE))
        # 書き込み先を写しに替える
        for m, names in ((koushin, ("ROOT", "D")), (koushin.build, ("ROOT",)), (db, ("ROOT",))):
            for n in names:
                keep[(m, n)] = getattr(m, n)
                setattr(m, n, tmp / "data" if n == "D" else tmp)
        for f in (db.load_obs, db.save_obs, db.load_sources, db.save_sources, db.load_json, koushin.build.build_json, koushin.build.render, koushin.build.write):
            keep[f] = f.__defaults__
            f.__defaults__ = tuple(tmp if x == HERE else x for x in f.__defaults__)

        def put(period, value):                         # 待機児童を、試験の始まりの形(2025年まで)にそろえる
            obs = {k: v for k, v in db.load_obs().items() if k[0] != "cfa.taiki" or k[2] in ("2017", "2025")}
            obs[("cfa.taiki", db.JAPAN, "2025")]["value"] = str(value)
            src = db.load_sources()
            src["taiki"].update(period=period, as_of=f"{period}年4月", next="2026-12", look={"next": ["https://x/torimatome/r{r}"]})
            src["taiki"].pop("hold", None)
            return obs, src

        def run(page, value=2254):
            r = koushin.Run(day, Fake({"torimatome/r8": page} if page else {}))
            r.obs, r.sources = put("2025", value)
            r.todo = {"claude": {}, "sola": {}}
            r.program(r.sources["taiki"])
            return r

        r = run(None)
        assert not r.report and not r.todo["claude"], "新しい版がないのに、何かした"
        r = run(taiki.replace("待機児童数は", "待っている子どもの数は"))
        assert "taiki" in r.todo["claude"] and db.last(r.obs, "cfa.taiki") == ("2025", 2254), "形が変わったのに Claude に渡していない"
        r = run(taiki.replace("181人", "2,000人"))
        assert "taiki" in r.todo["claude"], "前の値が合わないのに通した"
        r = run(taiki.replace("2,435人", "9,435人").replace("181人", "7,181人"))
        assert any("大きく動いた" in w for w in r.todo["claude"]["taiki"]["why"]) and not r.todo["sola"] and (tmp / "data/hold/taiki.json").exists(), "大きな動きを止めていない"
        r = run(taiki)
        assert any("向きが変わる" in w for w in r.todo["claude"]["taiki"]["why"]), "向きの変化を止めていない"
        was = copy.deepcopy(r.sources["taiki"])
        assert was["period"] == "2025" and "hold" in was, "止めたのに台帳が進んだ"
        # Claude の返事: 新しい版なし、見つけ方の直し
        box = tmp / "data/inbox"
        box.mkdir(exist_ok=True)
        for answer, want in ({"none": True}, lambda q: "taiki" not in q.todo["claude"] and q.sources["taiki"]["period"] == "2025"), ({"look": {"next": ["https://x/moved/r{r}"]}}, lambda q: q.todo["claude"]["taiki"].get("check")), ({"unsure": "表がない"}, lambda q: "taiki" in q.todo["sola"] and "taiki" not in q.todo["claude"]):
            q = koushin.Run(day, Fake({"moved/r8": taiki}))
            q.obs, q.sources = put("2025", 2254)
            q.todo = {"claude": {"taiki": {}}, "sola": {}}
            (box / "taiki.json").write_text(json.dumps(dict(source="taiki", **answer)), encoding="utf-8")
            q.inbox()
            assert want(q) and not list(box.iterdir()), f"Claude の返事を受け取れない: {answer}"
        # 確かめた印があれば、大きな動きも出す。結論が崩れたのに文章を直していなければ、何も出さずに失敗する
        for number, ok in ((2435, True), (9435, False)):
            q = koushin.Run(day, Fake({}))
            q.obs, q.sources = put("2025", 2254)
            db.save_obs(q.obs)
            db.save_sources(q.sources)
            q.todo = {"claude": {}, "sola": {}}
            (box / "taiki.json").write_text(json.dumps(dict(source="taiki", period="2026", as_of="2026年4月", url="https://x", seen="待機児童数は", values=[dict(indicator="cfa.taiki", value=number, prev=2254)])), encoding="utf-8")
            try:
                q.inbox()
                assert ok and db.last(q.obs, "cfa.taiki") == ("2026", 2435) and (tmp / "data/kakunin.csv").exists(), "確かめた数字が出ない"
            except SystemExit:
                assert not ok and db.last(db.load_obs(), "cfa.taiki") == ("2025", 2254), "文章を直していないのに出した"
        # 相手のサイトが止まっている: 2週目までは宿題にしない。3週で宿題。同じ週に2回動いても1回。開けたら消える
        week = lambda n: day + datetime.timedelta(days=n)
        todo = {"claude": {}, "sola": {}}
        def at(n, page, who="program"):
            q = koushin.Run(week(n), Fake({"torimatome/r8": page, "x/list": page}))
            q.obs, q.sources = put("2025", 2254)
            q.sources = {"taiki": q.sources["taiki"]}
            q.todo = todo
            q.watch = {}
            if who == "claude":
                q.sources["taiki"].update(who="claude", find="数字を読む", look={"watch": "https://x/list", "links": "r\\d+"})
            q.weekly()
            return q
        for who in ("program", "claude"):
            todo.update(claude={}, sola={}, retry={})
            stop = look.Down("HTTP 503")
            for n, weeks in ((0, 1), (1, 1), (7, 2)):
                at(n, stop, who)
                assert not todo["claude"] and todo["retry"]["taiki"]["weeks"] == weeks, f"止まっているだけなのに宿題にした: {who} {n}"
            at(14, stop, who)
            assert todo["claude"]["taiki"].get("down"), "3週続けて開けないのに宿題にしていない"
            q = at(21, taiki if who == "program" else '<a href="https://x/r8">r8</a>', who)
            assert not todo["retry"] and not todo["claude"].get("taiki", {}).get("down"), "開けたのに、止まっていたときの宿題が残った"
            todo.update(claude={}, retry={})
            at(28, taiki.replace("待機児童数は", "待っている子どもの数は") if who == "program" else "<p>別の形</p>", who)
            assert "taiki" in todo["claude"] and not todo["retry"], "開けたのに読めないとき、すぐ宿題にしていない"
        # 公表月になるまで取りに行かない。改定のない年もある資料は、公表月が過ぎたら次の公表月まで休む
        class Never(Fake):
            def raw(self, url):
                raise AssertionError("公表月でないのに取りに行った: " + url)
            text = html = exists = raw
        q = koushin.Run(datetime.date(2027, 1, 4), Never({}))
        q.sources = {k: v for k, v in db.load_sources(HERE).items() if v.get("months") and len(v["months"]) != 12}
        q.todo = {"claude": {}, "sola": {}}
        q.watch = {k: [] for k in q.sources}
        q.weekly()
        assert not q.todo["claude"], q.todo["claude"]
        src = dict(id="s", name="s", steady=True, months=[4], period="現行", next="2027-04", page="")
        q.today = datetime.date(2027, 4, 26); q.same(src); assert src["next"] == "2027-04"
        q.today = datetime.date(2027, 5, 3); q.same(src); assert src["next"] == "2028-04" and not q.todo["claude"]
        assert koushin.next_due({"months": list(range(1, 13))}, datetime.date(2026, 12, 8)) == "2027-01"
        assert look.busy("<html><body><h1>ただいまメンテナンス中です</h1></body></html>") and not look.busy("<p>道路メンテナンス年報を公表しました</p>")
        assert all(set(s["months"]) <= {2, 3, 6, 7, 9, 12} for s in db.load_sources(HERE).values() if s["who"] == "claude" and s["id"] != "road"), "Claude が動かない月に、Claude の資料がある"   # 道路メンテナンス年報は8月25日ごろに出るので、9月の回で読む
        # 改定: 前の値が少しだけ直されていたら、新しい方を使い、前の値を記録に残す
        src = r.sources["taiki"]
        ed = readers.taiki(lambda _: taiki)
        ed["values"][0]["prev"] = 2260
        obs = copy.deepcopy(r.obs)
        assert koushin.problems(ed, src, obs) == [], koushin.problems(ed, src, obs)
        ch = koushin.merge(ed, src, obs, "u", day, "試験")
        assert ("改定", "cfa.taiki", db.JAPAN, "2025", 2254, 2260) in ch and obs[("cfa.taiki", db.JAPAN, "2025")]["value"] == "2260", ch
        assert koushin.merge(ed, src, obs, "u", day, "試験") == [], "同じ版をもう一度入れて、何かが変わった"
        # 結論: 年金が大きく増えて足りるようになったら止まる
        now = koushin.figures.compute(r.obs, r.sources)
        assert koushin.gate([], now, dict(now, gap_own=-1000), r.obs), "結論が逆になるのに止めていない"
        assert not koushin.gate([], now, dict(now, gap_own=95000), r.obs), "結論が同じなのに止めた"
        # 向き: 時点の計算
        assert [koushin.before(x) for x in ("2026-01", "FY2025", "2025")] == ["2025-12", "FY2024", "2024"] and look.after("2026-12") == "2027-01"
    finally:
        for k, v in keep.items():
            if isinstance(k, tuple):
                setattr(k[0], k[1], v)
            else:
                k.__defaults__ = v
        shutil.rmtree(tmp)
    print("流れ: 変化なし、形の変化、合わない値、大きな動き、向きの変化、過去の直し、結論、Claudeの返事、確かめた後の公開、サイトの停止、公表月の11個を確かめた")


def history():
    """たまっている数字の並びで、連続する時点の動きが何回「大きい」になるか。"""
    import koushin
    obs, total, hits = db.load_obs(), 0, []
    for ind, area in sorted({k[:2] for k in obs}):
        s = db.series(obs, ind, area)
        for (p, x), (q, y) in zip(s, s[1:]):
            if koushin.before(q) == p:
                total += 1
                hits += [f"{ind} {p}→{q} {conclusions.big(ind, x, y)}"] if conclusions.big(ind, x, y) else []
    print(f"大きく動いた: 続いている時点の動き {total}回のうち {len(hits)}回", *hits, sep="\n - ")


if __name__ == "__main__":
    read_all()
    flow()
    history()
