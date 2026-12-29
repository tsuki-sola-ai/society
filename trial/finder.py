import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import db, look
web = look.Web(); S = db.load_sources()
for p in (S["seitou"]["page"], S["kokusei"]["look"]["watch"]):
    print("==", p)
    for l in look.links(web.html(p), p):
        if any(w in str(l) for w in ("交付", "報道", "kokusei", "年")):
            print(l)
