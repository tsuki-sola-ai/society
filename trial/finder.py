import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import db, look
web = look.Web(); S = db.load_sources()
s = dict(S["seitou"], period="2025")
try:
    u = look.find(s, web); print(u); print(web.text(u["main"], 5)[:900])
except Exception as e:
    print(repr(e))
for p in (S["seitou"]["page"], S["kokusei"]["look"]["watch"]):
    print("==", p)
    for l in web.links(p):
        print(l)
