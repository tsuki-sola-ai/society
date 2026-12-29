"""手元が1つ前の版だったことにして、今の版を自分で見つけて読めるか、全部の資料で確かめる。"""
import copy
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import db
import koushin
import look
import readers

obs, web = db.load_obs(), look.Web()


def one(src):
    s = copy.deepcopy(src)
    if s["period"] not in ("現行",) and "same" not in s["look"] and "pagelink" not in s["look"]:
        s["period"] = koushin.before(s["period"])
    try:
        if "compute" in s["look"]:
            return f"○ {s['id']}: 計算で作る"
        urls = look.find(s, web)
        if not urls:
            return f"× {s['id']}: 見つけられない"
        ed = readers.READERS[s["id"]](lambda name: web.text(urls[name], s.get("pages", 60)))
        same = [v for v in ed["values"] if (v["indicator"], v["area"], v["period"]) in obs]
        bad = [(v["indicator"], v["period"], obs[(v["indicator"], v["area"], v["period"])]["value"], v["value"]) for v in same if abs(db.num(obs[(v["indicator"], v["area"], v["period"])]["value"]) - v["value"]) > 1e-9]
        why = koushin.problems(ed, src, obs)
        return f"{'×' if bad or why else '○'} {s['id']}: {ed['as_of'] or ed['period']} 照合 {len(same)}/{len(ed['values'])} 違い {len(bad)} {bad[:3]} {why[:2]} {urls['main']}"
    except Exception as e:
        return f"× {s['id']}: {type(e).__name__} {e}"


with ThreadPoolExecutor(6) as ex:
    print("\n".join(ex.map(one, [s for s in db.load_sources().values() if s["who"] == "program"])))
for s in db.load_sources().values():
    if s["who"] == "claude" and "look" in s:
        try:
            print("○ 見張り", s["id"], len(look.fingerprint(s, web)), look.fingerprint(s, web)[:2])
        except Exception as e:
            print("× 見張り", s["id"], e)
