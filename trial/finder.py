import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import db, look, readers, koushin
web = look.Web(); S = db.load_sources(); obs = db.load_obs()
for i, s in S.items():
    if "hop" in s.get("look", {}):
        try:
            u = look.find(dict(s, period=koushin.before(s["period"])), web)
            ed = readers.READERS[i](lambda n: web.text(u[n], s.get("pages", 60)))
            print(i, u, ed["as_of"], [(v["indicator"], v["period"], v["value"], obs.get((v["indicator"], v["area"], v["period"]), {}).get("value")) for v in ed["values"]][:4], koushin.problems(ed, s, obs))
        except Exception as e:
            print("×", i, repr(e))
