"""scripts/views.py の試験。ネットにはつながない。"""
import contextlib
import io
import tempfile
from pathlib import Path

import views

assert views.count(200, '{"count":"1\u202f234"}') == 1234
assert views.count(404, '{"count":"0"}') == 0
for bad in [(500, ""), (429, '{"count":"3"}'), (404, "<html>not found</html>"), (404, "{}"), (200, '{"count":""}')]:
    try:
        views.count(*bad)
    except Exception:
        continue
    raise SystemExit(f"失敗を見逃した: {bad}")

real = views.paths()
assert "/society" in real and "/society/seiken/shikumi" in real and "/society/kanri" not in real, real

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / "a").mkdir()
    for f in (d / "index.html", d / "a/index.html"):
        f.write_text(views.TAG)
    table = {"/society": (200, '{"count":"3"}'), "/society/a": (404, '{"count":"0"}'), "TOTAL": (200, '{"count":"5"}')}
    got = views.collect(table.get, d, 0)
    assert got["total"] == 5 and got["pages"] == {"/society": 3, "/society/a": 0}
    # 取れないときは、前のファイルに触らない
    views.OUT = d / "views.json"
    views.OUT.write_text("前の数字")
    views.collect = lambda: 1 / 0
    with contextlib.redirect_stdout(io.StringIO()):
        views.main()
    assert views.OUT.read_text() == "前の数字"

# 接続が切れても、つなぎ直して続きを読む
class Conn:
    left = 2

    def __init__(self, *a, **k):
        pass

    def request(self, *a, **k):
        Conn.left -= 1
        if Conn.left >= 0:
            raise ConnectionResetError

    def getresponse(self):
        r = io.BytesIO(b'{"count":"7"}')
        r.status, r.headers = 200, {"Age": "600"}
        return r


views.http.client.HTTPSConnection, views.time.sleep = Conn, lambda s: None
with contextlib.redirect_stdout(io.StringIO()):
    get = views.Counter()
    assert views.count(*get("/x")) == 7 and get.age == 600
print("回数の試験OK")
