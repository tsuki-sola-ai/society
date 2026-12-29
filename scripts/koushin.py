#!/usr/bin/env python3
"""全ページの数字を、新しい版が出た分だけ更新する。毎週 GitHub Actions が動かす。

  python scripts/koushin.py                      # 新しい版を探し、あれば取り込んでページに反映する
  python scripts/koushin.py --inbox              # Claude が読んだ数字(data/inbox/*.json)を、同じ検算と門番に通して取り込む
  python scripts/koushin.py --release taiki      # 持ち主に聞いた数字を、返事をもらって反映する
  python scripts/koushin.py --none houjin        # Claude が見たが、新しい版はまだなかった
  python scripts/koushin.py --url taiki https://…  # 住所だけ教えて、読むのはプログラムに任せる

流れ:
  新しい版がない        → 何もしない
  あって、読めた        → 検算して、増えた時点だけ足す。過去の値が直されていたら新しい方を使い、前の値は data/changes.csv に残す
  相手のサイトが止まっている → 何もせず、翌週に読み直す。3週続けて開けないときだけ Claude に渡す
  形が変わって読めない・検算が合わない → data/todo.json の claude に入れる(Claude が読み直し、読み取り役も直す)
  大きく動いた・結論が変わる → ページには出さず data/hold/ に置く。Claude が元の資料で確かめ、文章も数字に合わせてから出す。人の承認は待たない
  Claude にも確かめられない → data/todo.json の sola に入れる。持ち主に聞くのはこのときだけ
"""
import copy
import csv
import datetime
import json
import subprocess
import sys
from pathlib import Path

import build
import conclusions
import figures
import look
import readers
from bindings import Bind, bindings
from db import JAPAN, ROOT, last, load_json, load_obs, load_sources, num, save_obs, save_sources, series

D = ROOT / "data"


def ym(date):
    return date.strftime("%Y-%m")


def months_between(a, b):
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def before(period):
    """1つ前の時点。2026-01 → 2025-12、FY2025 → FY2024。"""
    if "-" in period:
        y, m = map(int, period.split("-"))
        return f"{y - (m == 1)}-{(m - 2) % 12 + 1:02d}"
    return ("FY" if period.startswith("FY") else "") + str(int(period.replace("FY", "")) - 1) if period[-1].isdigit() else ""


def next_due(src, today):
    """次に見始める月。その月になるまでは、資料を取りに行かない。"""
    later = [m for m in src["months"] if m > today.month]
    return f"{today.year}-{later[0]:02d}" if later else f"{today.year + 1}-{src['months'][0]:02d}" if src["months"] else ""


def read_json(path, empty):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


def write_json(path, data):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ---------- 検算 ----------

def problems(ed, src, obs):
    """入れる前に分かる間違い。1つでもあれば、読み違いとして入れない。"""
    out, seen = [], {(v["indicator"], v["area"], v["period"]): v["value"] for v in ed["values"]}
    tied = 0                                              # 手元の値と照らし合わせられた数
    for (ind, area, per), v in seen.items():
        old = obs.get((ind, area, per))
        if old is not None:
            tied += 1
            if conclusions.big(ind, num(old["value"]), v):
                out.append(f"{ind} {per}: 手元の同じ時点の値 {old['value']} と、資料の {v} が大きく違う。別の表か、数え方の違う数字かもしれない")
    for v in ed["values"]:
        old = obs.get((v["indicator"], v["area"], before(v["period"])))
        if v["prev"] is not None and old is not None:
            tied += 1
            if conclusions.big(v["indicator"], num(old["value"]), v["prev"]):
                out.append(f"{v['indicator']}: 資料に載っている前の値 {v['prev']} が、手元の {old['value']} と大きく違う")
        if not any(k[0] == v["indicator"] for k in obs):
            out.append(f"{v['indicator']}: 知らない指標。名前を確かめる")
    for s in ed["sums"]:
        if "total" in s:
            got = sum(x for (i, a, p), x in seen.items() if i.startswith(s["like"]) and p == ed["period"])
            if abs(got - s["total"]) > s.get("within", 0):
                out.append(f"{s['like']}* の合計 {got:,} が、資料の合計 {s['total']:,} と合わない")
    if not tied and not ed["sums"]:
        out.append("手元の値とも、資料の中の合計とも照らし合わせられない")
    if ed["period"] != src["period"]:
        need = {(b.indicator, b.area) for b in bindings(load_json) if isinstance(b, Bind) and b.source == src["id"]}
        have = {k[:2] for k in seen}
        lack = sorted(i for i, a in need - have if not any(i.startswith(x) for x in src.get("optional", [])))
        if lack:
            out.append(f"ページが使う数字が足りない: {'、'.join(lack[:5])}{' ほか' if len(lack) > 5 else ''}({len(lack)}件)")
    return out


def merge(ed, src, obs, url, today, by):
    """増えた時点と、直された過去の値だけを入れる。[(種類, 指標, 地域, 時点, 前, 新)] を返す。"""
    changes = []
    unit = {k[0]: r["unit"] for k, r in obs.items()}
    rows = [(v["indicator"], v["area"], v["period"], v["value"], v.get("table", "")) for v in ed["values"]]
    rows += [(v["indicator"], v["area"], before(v["period"]), v["prev"], v.get("table", "")) for v in ed["values"] if v["prev"] is not None and before(v["period"])]
    done = set()
    for ind, area, per, value, table in rows:
        key = (ind, area, per)
        if key in done:
            continue
        done.add(key)
        old = obs.get(key)
        if old is not None and abs(num(old["value"]) - value) < 1e-9:
            continue
        changes.append(("改定" if old is not None else "追加", ind, area, per, num(old["value"]) if old else None, value))
        obs[key] = dict(indicator=ind, area=area, period=per, value=str(value), unit=unit[ind], source=url, fetched_at=today.isoformat(), source_id=src["id"], table=table, by=by)
    return changes


# ---------- 門番 ----------

def gate(changes, was, now, obs):
    """Claude に元の資料と文章を見直してもらう理由の一覧。空なら、そのまま公開してよい。"""
    out = []
    a, b = conclusions.judge(was), conclusions.judge(now)
    for (page, text), ok in b.items():
        if a[(page, text)] and not ok:
            out.append(f"結論が成り立たなくなる: {text}({page} のページ)")
    for ind, area in sorted({(c[1], c[2]) for c in changes}):
        s = series(obs, ind, area)
        fresh = {c[3] for c in changes if c[1] == ind and c[2] == area}
        if s[-1][0] in fresh and len(s) > 1:
            m = conclusions.big(ind, s[-2][1], s[-1][1])
            if m:
                out.append(f"大きく動いた: {ind} {s[-2][0]} → {s[-1][0]} {m}")
    for kind, ind, area, per, old, new in changes:
        if kind == "改定" and conclusions.big(ind, old, new):
            out.append(f"過去の値が大きく直された: {ind} {per} {conclusions.big(ind, old, new)}")
    for k in now:
        if k.endswith("_move") and was.get(k) != now[k]:
            out.append(f"増えたか減ったかの向きが変わる: 「{was[k]}」→「{now[k]}」")
    return out


# ---------- 実行 ----------

class Run:
    def __init__(self, today=None, web=None):
        self.today, self.web = today or datetime.date.today(), web or look.Web()
        self.obs, self.sources = load_obs(), load_sources()
        self.todo = read_json(D / "todo.json", {"claude": {}, "sola": {}})
        self.watch = read_json(D / "watch.json", {})
        self.report = []

    def say(self, src, text):
        self.report.append(f"{src['name']}: {text}")
        print("-", self.report[-1])

    def ask(self, who, src, why, **more):
        old = self.todo[who].get(src["id"], {})
        self.todo[who][src["id"]] = dict(name=src["name"], why=why, since=old.get("since", self.today.isoformat()), page=src["page"], **more)
        self.say(src, ("持ち主に聞く: " if who == "sola" else "Claude が確かめる: " if more.get("check") else "Claude が読む: ") + " / ".join(why))

    def take(self, src, ed, url, by, release=False, seen=""):
        """1つの版を、検算 → 門番 → 反映 の順に通す。"""
        bad = problems(ed, src, self.obs)
        if bad:
            return self.ask("claude", src, bad, url=url)
        obs = copy.deepcopy(self.obs)
        changes = merge(ed, src, obs, url, self.today, by)
        if not changes and (ed["period"] == src["period"] or src.get("steady")):
            return self.same(src)
        sources = copy.deepcopy(self.sources)
        s = sources[src["id"]]
        s.update(period=ed["period"], as_of=ed["as_of"] or f"{self.today.year}年{self.today.month}月に確認", checked=self.today.isoformat(), next=next_due(src, self.today))
        if "compute" not in src.get("look", {}):
            s["url"] = url
        try:
            was, now = figures.compute(self.obs, self.sources), figures.compute(obs, sources)
        except KeyError as e:                       # 同じ年の別の統計が、まだ入っていない
            return self.ask("claude", src, [f"計算に使う別の数字がまだない: {e}"], url=url)
        why = gate(changes, was, now, obs)
        if release and why:                          # 確かめ終わった数字。文章が古い結論のままなら、まだ出さない
            broken = [text for (_, text), ok in conclusions.judge(now).items() if not ok]
            if broken:
                return self.ask("claude", src, ["ページの文章と結論の条件(scripts/conclusions.py)を、新しい数字に合わせて直していない: " + "、".join(broken)], url=url, check=True, as_of=ed["as_of"])
            self.checked(src, ed, why, seen)
            why = []
        if why:
            write_json(D / "hold" / f"{src['id']}.json", dict(ed, source=src["id"], url=url, by=by))
            src["hold"] = ed["as_of"]
            return self.ask("claude", src, why, as_of=ed["as_of"], url=url, check=True, find="元の資料を開いて数字を確かめ、ページの文章を直す")
        keep = {p: p.read_text(encoding="utf-8") for p in [*D.glob("*.json"), D / "observations.csv", *ROOT.glob("**/*.html")]}
        try:
            save_obs(obs)
            s.pop("hold", None)
            save_sources(sources)
            texts = build.write(was, now, obs, sources)
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate.py")], capture_output=True, text=True)
            if r.returncode:
                raise ValueError("ページ全体の検算が通らない: " + " ".join(r.stdout.split("\n")[1:3]))
        except (ValueError, SystemExit) as e:
            for p, t in keep.items():
                p.write_text(t, encoding="utf-8")
            return self.ask("claude", src, [str(e)], url=url)
        self.obs, self.sources = obs, sources
        for who in self.todo:
            self.todo[who].pop(src["id"], None)
        (D / "hold" / f"{src['id']}.json").unlink(missing_ok=True)
        self.log(changes, src)
        n, m = sum(c[0] == "追加" for c in changes), sum(c[0] == "改定" for c in changes)
        self.say(src, f"{ed['as_of']} を反映(増えた {n}、直された {m})" + "".join(f"\n    {t}" for t in texts if "「" in t))

    def checked(self, src, ed, why, seen):
        """大きな動きを、だれが何を見て確かめたかの記録。"""
        path = D / "kakunin.csv"
        new = not path.exists()
        with path.open("a", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            if new:
                w.writerow(["date", "source_id", "as_of", "why", "seen"])
            w.writerow([self.today.isoformat(), src["id"], ed["as_of"], " / ".join(why), seen])

    def log(self, changes, src):
        path = D / "changes.csv"
        new = not path.exists()
        with path.open("a", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            if new:
                w.writerow(["date", "indicator", "area", "period", "old", "new", "source_id"])
            w.writerows([self.today.isoformat(), c[1], c[2], c[3], c[4], c[5], src["id"]] for c in changes if c[0] == "改定")

    def same(self, src):
        """新しい版がなかった。改定のない年もある資料(steady)は、公表月が過ぎたら次の公表月まで休む。"""
        src["checked"] = self.today.isoformat()
        monthly = len(src["months"]) == 12
        if src.get("steady"):
            if ym(self.today) > src["next"]:
                src["next"] = next_due(src, self.today)
        elif months_between(src["period"] if monthly and "-" in src["period"] else src["next"], ym(self.today)) >= src.get("late", 3):
            self.ask("claude", src, ["出るはずの月を過ぎても、新しい版が見つからない。公表の場所か名前が変わったかもしれない"], url=src["page"])

    def down(self, src, e):
        """相手のサイトの都合で開けない。翌週に読み直し、3週続いたら Claude に渡す。同じ週に何度動かしても1回と数える。"""
        was = self.todo.setdefault("retry", {}).get(src["id"])
        now = was or dict(name=src["name"], weeks=0, first=self.today.isoformat(), last="")
        if not now["last"] or (self.today - datetime.date.fromisoformat(now["last"])).days >= 5:
            now.update(weeks=now["weeks"] + 1, last=self.today.isoformat())
        now["why"] = str(e)
        self.todo["retry"][src["id"]] = now
        if now["weeks"] >= 3:
            return self.ask("claude", src, [f"{now['first']} から3週続けて開けない: {e}"], url=src["page"], down=True, **({"find": src["find"]} if "find" in src else {}))
        self.say(src, f"相手のサイトを開けない。翌週に読み直す({now['weeks']}週目、{e})")

    def opened(self, src):
        """開けた。止まっていた間の記録と、そのために出した宿題を消す。"""
        self.todo.get("retry", {}).pop(src["id"], None)
        if self.todo["claude"].get(src["id"], {}).get("down"):
            self.todo["claude"].pop(src["id"])

    def busy(self, src):
        """Claude か持ち主の返事を待っている。サイトが止まっているだけの宿題なら、プログラムも毎週試し続ける。"""
        return src["id"] in self.todo["sola"] or src["id"] in self.todo["claude"] and not self.todo["claude"][src["id"]].get("down")

    # 1つの資料を見る
    def program(self, src, urls=None):
        try:
            if "compute" in src["look"]:
                ed = self.average(src)
                urls = {"main": src["url"]}
            else:
                urls = urls or look.find(src, self.web)
                if urls:
                    ed = readers.READERS[src["id"]](lambda name: self.web.text(urls[name], src.get("pages", 60)))
        except look.Down as e:       # 相手の都合。形は変わっていないかもしれないので、まだ Claude に渡さない
            return self.down(src, e)
        except Exception as e:       # 資料は開けたのに読めない。Claude に渡す。ページは前のまま
            self.opened(src)
            return self.ask("claude", src, [f"{type(e).__name__}: {e}"], url=(urls or {}).get("main", src["page"]))
        self.opened(src)
        if not urls or ed is None:
            return self.same(src)
        if ed["period"] < src["period"] and ed["period"][:2] == src["period"][:2]:
            return self.ask("claude", src, [f"手元の {src['as_of']} より古い版({ed['as_of']})を読んだ"], url=urls["main"])
        self.take(src, ed, urls["main"], "プログラム")

    def average(self, src):
        """被保護者調査の、年度の12か月平均。12か月そろったら作る。"""
        fy = look.after(src["period"])
        y = int(fy[2:])
        got = [self.obs.get(("hihogo.elderly_households", JAPAN, f"{y + (m < 4)}-{m:02d}")) for m in (4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3)]
        if None in got:
            return None
        return readers.edition(fy, f"{y}年度", [readers.V("hihogo.elderly_households_fy", round(sum(num(r["value"]) for r in got) / 12))], [dict(like="hihogo.", note="12か月の平均")])

    def claude(self, src):
        if self.busy(src):
            return
        if "look" in src:
            if src["next"] > ym(self.today) and src["id"] in self.watch:
                return                                    # 公表月が決まっているものは、その月まで見に行かない
            try:
                got = look.fingerprint(src, self.web)
            except look.Down as e:
                return self.down(src, e)
            except Exception as e:
                self.opened(src)
                return self.ask("claude", src, [f"公表ページの形が変わった: {e}"], url=src["page"], find=src["find"])
            self.opened(src)
            old = self.watch.get(src["id"])
            self.watch[src["id"]] = got
            src["checked"] = self.today.isoformat()
            fresh = [x for x in got if x not in (old or got)]
            if fresh:
                return self.ask("claude", src, ["公表ページに新しいものが出た: " + "、".join(fresh[:3])], url=src["look"].get("watch") or src["look"].get("hash"), find=src["find"])
        wait = 6 if "look" in src else 0
        if src["next"] and months_between(src["next"], ym(self.today)) >= wait:
            self.ask("claude", src, ["年に1回の点検" if not wait else "出るはずの月を半年過ぎた"], url=src["page"], find=src["find"])

    def save(self):
        save_sources(self.sources)
        write_json(D / "todo.json", self.todo)
        write_json(D / "watch.json", self.watch)

    def weekly(self, only=None):
        for i in list(self.sources):
            src = self.sources[i]
            if only and i not in only:
                continue
            if src["who"] == "program" and not self.busy(src) and src["next"] <= ym(self.today):
                for _ in range(12):                      # 毎月の資料が何か月か分たまっていたら、続けて読む
                    was = src["period"]
                    self.program(src)
                    src = self.sources[i]
                    if src["period"] == was or len(src["months"]) != 12:
                        break
            elif src["who"] == "claude":
                self.claude(src)
        self.save()

    def inbox(self, folder=None):
        for path in sorted((folder or D / "inbox").glob("*.json")):
            x = json.loads(path.read_text(encoding="utf-8"))
            src = self.sources[x["source"]]
            path.unlink()
            if x.get("none"):                       # 読んだが、新しい版はまだなかった
                self.none([src["id"]], save=False)
                continue
            if "look" in x:                         # 公表の場所か名前が変わっていた。直した見つけ方で、プログラムがもう一度読む
                src.update(page=x.get("page", src["page"]), look=x["look"])
                self.todo["claude"].pop(src["id"], None)
                self.program(src) if src["who"] == "program" else self.claude(src)
                continue
            if x.get("unsure"):                     # 元の資料を見ても確かめられなかった。持ち主に聞く
                was = self.todo["claude"].pop(src["id"], {})
                self.ask("sola", src, [x["unsure"]], as_of=was.get("as_of", ""))
                continue
            seen = x.get("seen", "").strip()        # 資料のどこに、何と書いてあったか。これがあれば、大きな動きでも出す
            held = D / "hold" / f"{src['id']}.json"
            if "values" not in x:                   # 止めてあった数字を確かめた
                if not seen or not held.exists():
                    raise SystemExit(f"{src['id']}: 確かめた印(seen)か、止めてある数字がない")
                x = dict(json.loads(held.read_text(encoding="utf-8")), seen=seen)
            ed = dict(period=x["period"], as_of=x["as_of"], sums=x.get("sums", []), values=[dict(dict(prev=None, area=JAPAN, table="", period=x["period"]), **v) for v in x["values"]])
            self.take(src, ed, x["url"], x.get("by", "Claude"), release=bool(seen), seen=seen)
            if seen and src["id"] in self.todo["claude"]:   # 文章だけが先に変わらないよう、ここで失敗にして何も出さない
                raise SystemExit(f"{src['id']}: 確かめた数字を反映できなかった")
        self.save()

    def release(self, ids):
        for i in ids or list(self.todo["sola"]):
            x = json.loads((D / "hold" / f"{i}.json").read_text(encoding="utf-8"))
            self.take(self.sources[i], x, x["url"], x["by"], release=True, seen="持ち主の返事")
        self.save()

    def none(self, ids, save=True):
        for i in ids:
            src = self.sources[i]
            self.todo["claude"].pop(i, None)
            src.update(checked=self.today.isoformat(), next=next_due(src, self.today))
            self.say(src, f"新しい版なし。次は {src['next'] or '公表ページが変わったとき'}")
        if save:
            self.save()


if __name__ == "__main__":
    args = sys.argv[1:]
    day = datetime.date.fromisoformat(args.pop(args.index("--today") + 1)) if "--today" in args else None
    args = [a for a in args if a != "--today"]
    run = Run(day)
    if not args or args[0] == "--only":
        run.weekly(args[1:])
    elif args[0] == "--inbox":
        run.inbox()
    elif args[0] == "--release":
        run.release([a for a in args[1:] if a != "all"])
    elif args[0] == "--none":
        run.none(args[1:])
    elif args[0] == "--url":
        run.program(run.sources[args[1]], {"main": args[2]})
        run.save()
    if not run.report:
        print("新しい版はなかった")
