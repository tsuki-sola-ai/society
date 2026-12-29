"""新しい版が出たかを、AIなしで見分ける。台帳の look に書いた見方を使う。

  {"next": ["https://…/k-tyosa{yy}/dl/03.pdf", …]}   次の時点の住所を当てはめて、あれば新しい版
  {"page": 住所, "link": 文字の型}                    公表ページの中で、型に合うリンクの年がいちばん新しいもの
  {"hop": 文字の型}                                   見つけたページの先に、もう1回リンクをたどる
  {"index": 住所, "link": 文字の型}                   次の時点の公表ページがあれば、その中のリンク
  {"same": 住所} / {"pagelink": 住所, "link": 型}     住所が変わらず中身だけ替わるもの。毎回読んで比べる
Claude が読む資料は、変わったときだけ知らせる。
  {"watch": 住所, "links": 型} / {"watch": 住所, "text": 型} / {"hash": 住所}   リンクの顔ぶれ / 文字 / 中身の指紋
"""
import hashlib
import html
import io
import re
import unicodedata
from urllib.parse import urljoin

AGENT = {"User-Agent": "society-data-bot (github.com/tsuki-sola-ai/society)"}


class Down(Exception):
    """相手のサイトの都合で開けない(つながらない、時間切れ、503、メンテナンスの案内)。資料の形の問題ではないので、翌週に読み直す。"""


BUSY = re.compile(r"メンテナンス中|メンテナンスのため|メンテナンスを(実施|行)|サービスを(一時)?停止|(ただいま|現在)[^。<]{0,30}(停止|混み合|つながりにく|ご利用(に)?(なれ|いただけ))|アクセスが集中|一時的に(ご)?(利用|アクセス)(でき|いただけ)|Service (Temporarily )?Unavailable|under maintenance", re.I)


def busy(text):
    """200 で返ってくる、メンテナンスや混雑の案内か。本物の資料は文が長いので、短いページだけを見る。"""
    body = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)))
    return len(body) < 1500 and bool(BUSY.search(body))


class Web:
    """ネットワークの窓口。試験のときは、同じ形の別のもの(tests)に差し替える。"""

    def raw(self, url):
        import requests
        for i in range(3):
            try:
                r = requests.get(url, timeout=60, headers=AGENT)
                break
            except requests.RequestException as e:
                if i == 2:
                    raise Down(f"つながらない({type(e).__name__})") from e
        if r.status_code in (404, 410):
            return None
        if r.status_code >= 400:
            raise Down(f"HTTP {r.status_code}")
        pdf = b"%PDF" in r.content[:1024]
        if not pdf and url.split("?")[0].lower().endswith(".pdf"):
            raise Down("PDF の代わりに別のページが返ってきた")
        if not pdf and "text/" in r.headers.get("content-type", "text/"):
            r.encoding = r.apparent_encoding
            if busy(r.text):
                raise Down("メンテナンスか混雑の案内が出ている")
        return r

    def exists(self, url):
        return self.raw(url) is not None

    def html(self, url):
        r = self.raw(url)
        if r is None:
            raise Down(f"ページがない(404): {url}")
        r.encoding = r.apparent_encoding
        return r.text

    def text(self, url, pages=60):
        """PDF か HTML を文字にする。"""
        r = self.raw(url)
        if r is None:
            raise Down(f"資料がない(404): {url}")
        at = r.content.find(b"%PDF", 0, 1024)
        if at < 0:
            r.encoding = r.apparent_encoding
            return r.text
        import pdfplumber
        with pdfplumber.open(io.BytesIO(r.content[at:])) as pdf:
            text = "\n".join(p.extract_text() or "" for p in pdf.pages[:pages])
        if len(text.strip()) < 200:
            raise ValueError("文字が入っていない PDF(画像だけ)")
        return text


def links(page, base):
    out = []
    for href, body in re.findall(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', page, flags=re.S):
        out.append((urljoin(base, html.unescape(href)), re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()))
    return out


def year_in(text):
    """文字の中の年。令和8年 → 2026、令和元年 → 2019、2026年 → 2026。全角の数字も読む。"""
    text = text.translate(str.maketrans("０１２３４５６７８９", "0123456789"))
    m = re.search(r"令和 ?(\d+|元)", text)
    if m:
        return 2018 + (1 if m[1] == "元" else int(m[1]))
    m = re.search(r"(20\d\d)", text)
    return int(m[1]) if m else None


def after(period):
    """1つ先の時点。2026-09 → 2026-10、FY2025 → FY2026、2025 → 2026。"""
    if "-" in period:
        y, m = map(int, period.split("-"))
        return f"{y + m // 12}-{m % 12 + 1:02d}"
    return ("FY" if period.startswith("FY") else "") + str(int(period.replace("FY", "")) + 1)


def fill(url, period, shift=0):
    y = int(period.replace("FY", "")[:4]) + shift
    m = period[5:7] if "-" in period else ""
    return url.format(y=y, yy=f"{y % 100:02d}", r=y - 2018, rr=f"{y - 2018:02d}", mm=m)


def find(src, web):
    """新しい版があれば、読む資料の住所 {名前: 住所} を返す。なければ None。"""
    look, period = src["look"], src["period"]
    names = src.get("files", ["main"])
    if "next" in look:
        nxt = after(period)
        for shift in look.get("shifts", [look.get("shift", 0)]):
            urls = [fill(u, nxt, shift) for u in look["next"]]
            if web.exists(urls[0]):
                return dict(zip(names, urls))
        return None
    if "same" in look:
        return {"main": look["same"]}
    if "pagelink" in look or "index" in look:
        page = look.get("pagelink") or fill(look["index"], after(period), look.get("shift", 0))
        if "index" in look and not web.exists(page):
            return None
        url = next((u for u, t in links(web.html(page), page) if re.search(look["link"], t + " " + u)), None)
        if url is None:
            raise ValueError("公表ページに、資料のリンクが見つからない")
        return {"main": url}
    have = int(period.replace("FY", "")[:4])
    best, page = None, web.html(look["page"])
    whole = re.search(look["year"], page) if "year" in look else None        # 年がページの見出しにだけ書かれているもの
    for url, text in links(page, look["page"]):
        if re.search(look["link"], text):
            y = int(whole[1]) if whole else year_in(text)
            if y and y - look.get("ahead", 0) > have and (best is None or y > best[0]):
                best = (y, url)
    if best is None:
        return None
    url = best[1]
    if "hop" in look:
        url = next((u for u, t in links(web.html(url), url) if re.search(look["hop"], t + " " + u)), None)
        if url is None:
            raise ValueError("公表ページの先に、資料のリンクが見つからない")
    return {"main": url}


def fingerprint(src, web):
    """Claude が読む資料の、公表ページの顔ぶれ。前と比べて増えたものが、新しい版の手がかりになる。"""
    look = src["look"]
    if "hash" in look:
        return [hashlib.sha1("".join(re.findall(r"\d", web.text(look["hash"], 5))).encode()).hexdigest()]
    page = web.html(look["watch"])
    if "text" in look:
        got = sorted(set(re.findall(look["text"], unicodedata.normalize("NFKC", re.sub(r"<[^>]+>", " ", page)))))
    else:
        got = sorted({f"{t[:60]} {u}" for u, t in links(page, look["watch"]) if re.search(look["links"], t) or re.search(look["links"], u)})
    if not got and not src.get("quiet"):
        raise ValueError("公表ページに、見張るものが1つもない")
    return got
