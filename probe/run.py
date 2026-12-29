"""資料を取ってきて、文字にして probe/out に置く。試しのためだけのもの。"""
import io
import re
from pathlib import Path

import pdfplumber
import requests

out = Path("probe/out")
out.mkdir(parents=True, exist_ok=True)
for f in out.iterdir():
    f.unlink()
log = []
for line in Path("probe/urls.txt").read_text().splitlines():
    if not line.strip():
        continue
    name, url, pages = (line.split() + ["1-4"])[:3]
    try:
        r = requests.get(url, timeout=60, headers={"User-Agent": "society-data-bot (github.com/tsuki-sola-ai/society)"})
        at = r.content.find(b"%PDF", 0, 1024)
        body = r.content[max(at, 0):]
        kind = "pdf" if at >= 0 else r.headers.get("content-type", "")
        log.append(f"{name}\t{r.status_code}\t{kind}\t{len(r.content)}\t{r.headers.get('last-modified')}\t{url}")
        if r.status_code != 200:
            continue
        if kind == "pdf":
            a, b = map(int, pages.split("-"))
            with pdfplumber.open(io.BytesIO(body)) as pdf:
                text = f"全{len(pdf.pages)}ページ\n" + "\n".join(f"--- {i + 1}\n" + (p.extract_text() or "") for i, p in enumerate(pdf.pages[:b]) if i + 1 >= a)
        else:
            r.encoding = r.apparent_encoding
            text = re.sub(r"<(script|style).*?</\1>", "", r.text, flags=re.S)
        (out / f"{name}.txt").write_text(text[:400000])
    except Exception as e:
        log.append(f"{name}\t失敗\t{e!r}\t{url}")
(out / "_log.txt").write_text("\n".join(log))
print("\n".join(log))
