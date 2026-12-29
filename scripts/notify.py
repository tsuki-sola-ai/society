#!/usr/bin/env python3
"""残っている仕事を GitHub の Issue で知らせる。Actions の中で gh を使う。

確認待ち(sola)は、持ち主に割り当てた1つの Issue にまとめる。持ち主が「公開」と書き込むと、止めておいた数字が反映される。
Claude の宿題は、別の1つの Issue にまとめる。どちらも、なくなれば閉じる。
"""
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = os.environ["GITHUB_REPOSITORY"]


def gh(path, method="GET", **data):
    r = subprocess.run(["gh", "api", "-X", method, f"repos/{REPO}/{path}"] + (["--input", "-"] if data else []), input=json.dumps(data) if data else None, capture_output=True, text=True, check=True)
    return json.loads(r.stdout or "null")


def sync(label, title, items, lead, tail, assign):
    found = [i for i in gh(f"issues?state=open&labels={label}&per_page=10") if "pull_request" not in i]
    if not items:
        for i in found:
            gh(f"issues/{i['number']}", "PATCH", state="closed")
        return
    body = lead + "\n\n" + "\n\n".join(f"**{x['name']}**" + "".join(f"\n- {w}" for w in x["why"]) + f"\n- 公表ページ: {x['page']}" for x in items.values()) + "\n\n" + tail
    if not found:
        gh("issues", "POST", title=title, body=body, labels=[label], assignees=[REPO.split("/")[0]] if assign else [])
    elif found[0]["body"].strip() != body.strip():
        gh(f"issues/{found[0]['number']}", "PATCH", body=body)
        gh(f"issues/{found[0]['number']}/comments", "POST", body="内容が変わりました。上の一覧を見てください。")


todo = json.loads((ROOT / "data" / "todo.json").read_text(encoding="utf-8")) if (ROOT / "data" / "todo.json").exists() else {"sola": {}, "claude": {}}
sync("kakunin", "数字の確認をお願いします", todo["sola"], "新しい版が出ましたが、数字が大きく動いたか、結論に関わるので、公開を止めています。ページには前の数字が出ています。",
     "このまま出してよければ、「公開」とだけ書き込んでください。直したいときは、Claude に相談してください。", True)
sync("claude", "Claude の宿題", todo["claude"], "プログラムでは読めなかった資料です。`docs/claude-shukudai.md` の手順で進めます。", "持ち主がすることはありません。", False)
