"""1つ前の版を持っていることにして、20資料を全部読み、見張りのページも全部開く。"""
import copy, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import db, koushin, look, readers
S, web = db.load_sources(), look.Web()
def one(s):
    try:
        if s["who"] == "claude":
            return f"○ 見張り {s['id']} {len(look.fingerprint(s, web))}"
        if "compute" in s["look"]:
            return "○ 計算"
        old = copy.deepcopy(s)
        if not {"same", "pagelink"} & set(s["look"]):
            old["period"] = koushin.before(s["period"])
        u = look.find(old, web)
        ed = readers.READERS[s["id"]](lambda n: web.text(u[n], s.get("pages", 60)))
        return f"{'○' if ed['period'] == s['period'] else '×'} {s['id']} {ed['period']}"
    except Exception as e:
        return f"× {s['id']} {type(e).__name__} {e}"
with ThreadPoolExecutor(6) as ex:
    print("\n".join(ex.map(one, [s for s in S.values() if "look" in s])))
