# society

公的統計を、暮らしの実感に引き寄せて見るためのサイトです。

公開ページ: https://tsuki-sola-ai.github.io/society/

## いまあるもの

- **問いの一覧** (`index.html`): トップページ。問いを並べた目次
- **年金だけで暮らせるのか** (`nenkin/`): 年金月額の分布に生活扶助の目安を重ね、生活保護が実際に届いているかを数字で見る
- **データの管理状況** (`kanri/`): 問いごとの取得先、頻度、取得方法、主なデータ、手元の最新時点の一覧

## 構成

| 場所 | 中身 |
|---|---|
| `index.html` | 問いの一覧。`data/questions.json` を読んで並べる |
| `nenkin/index.html` | 問いの要約ページ(くわしいデータは `nenkin/kuwashiku/`、地域別は `nenkin/chiiki/`)。ビルド不要の静的HTMLで、`data/` を読んで描画する |
| `kanri/index.html` | 管理用の一覧。`data/questions.json` と `data/observations.csv` から作る |
| `assets/base.css` | 一覧と管理ページの共通スタイル |
| `assets/views.js` | 見られた回数の表示。集計は GoatCounter(クッキーなし)で、表示は `data/views.json` を読む。管理ページは計測していない |
| `data/views.json` | 見られた回数と、その時点。`.github/workflows/views.yml` が毎朝 `scripts/views.py` で取る。取れない日は前の数字のまま |
| `data/questions.json` | 問いの台帳。問いごとの取得先、頻度、取得方法、主なデータ |
| `data/pension.json` | 年金月額階級別の受給権者数(年1回、自動更新) |
| `data/thresholds.json` | 必要な額の元になる生活保護の基準(生活扶助の例と住宅扶助の上限。制度改定時に自動更新) |
| `data/kakei.json` | 家計簿の費目と金額(家計調査の65歳以上単身無職世帯。年1回、自動更新) |
| `data/supports.json` | 年金が少なくても暮らせている理由の数字(持ち家、所得の内訳、貯蓄、生活意識。自動更新) |
| `data/outlook.json` | 今後の見通し(国の機関による将来推計。実績と推計の区別つき) |
| `data/pension_avg.json` | 年金の平均額と基礎年金の満額(年1回、自動更新) |
| `data/reach.json` | 受給実態の数字。高齢者世帯の3項目は毎月更新 |
| `data/observations.csv` | 蓄積用のテーブル。取得した値を上書きせず1行ずつ積み上げる |
| `data/sources.json` | 出典の台帳。いつの版を持っているか、次にいつ見るか、どう見つけるか |
| `data/claims.json` | 文章の中の動く数字の一覧 |
| `scripts/koushin.py` | 新しい版を探して、検算と門番に通し、ページに反映する |
| `scripts/validate.py` | 検算。通らないデータは反映しない |
| `.github/workflows/update-data.yml` | 毎週月曜に確認→検算→反映。手動実行もできる |

## ページの型

問いのページは、どれも次の順で書きます。

1. **問い**: 普通の人が口にする疑問の形で
2. **結論(簡潔に)**: 数行で答えを言い切る
3. **公開情報の分析**: 結論の根拠を、統計ごとに順に示す
4. **結論(詳細) → 対策**: 分析を踏まえた結論と、分からなかったこと
5. **参考: 今後の見通し**(あれば): 将来の推計。現在の統計に基づく結論とは分けて、結論の下に置く
6. **出典**

## 問いを足すとき

1. `新しいフォルダ/index.html` に問いのページを作る
2. `data/questions.json` に、問い、簡潔な結論、取得先を1件足す。`category` に分類(年金と暮らし、政治と制度、町の施設)を書くと、一覧のその見出しの下に並ぶ。新しい分類名を書けば見出しが増える。中心のページの下に小さく置くページは `"detail": true` を足す
3. 一覧と管理ページには自動で載る。`scripts/validate.py` が台帳の抜けを検査する

## データの更新

手で数字を書き換えません。毎週月曜に `.github/workflows/update-data.yml` が `scripts/koushin.py` を動かします。

1. 台帳 `data/sources.json` を見て、新しい版が出る月のものだけ、出たかを確かめる(`scripts/look.py`)
2. 出ていれば `scripts/readers.py` が読む。増えた時点だけを `data/observations.csv` に足す
3. 検算する。前の値、合計、内訳が合わなければ、読み違いとして入れない
4. 門番が見る。数字が大きく動いたとき(`scripts/conclusions.py` の `LIMITS`)と、結論が成り立たなくなるとき(同じく `RULES`)は、いったん止める。Claude が元の資料で確かめ、文章も数字に合わせてから出す。Claude にも確かめられないときだけ、持ち主に Issue で聞く
5. `scripts/build.py` が、ページの読む JSON と、文章の中の数字(`data/claims.json`)を書き直す

読めなかったものだけが `data/todo.json` に残り、2、3、6、7、9、12月の25日に Claude が読みます(`docs/claude-shukudai.md`)。
相手のサイトが止まっていて開けないときは `retry` に数え、翌週に読み直します。3週続いたときだけ Claude に渡し、その間もプログラムは試し続けます。

手元で試すとき:

```
pip install requests pdfplumber
python scripts/test_koushin.py                 # 試験(ネットワークなし)
python scripts/koushin.py                      # 新しい版を探して反映
python scripts/validate.py && python scripts/build.py --check
python -m http.server                          # http://localhost:8000 で表示
```

### 新しいページを足すとき

1. 出典を `data/sources.json` に足し、`data/questions.json` の取得先に `source_id` を書く。「いつの数字か」は自動でページの下に出る
2. 動く数字は `data/observations.csv` に入れ、JSON は `scripts/bindings.py`、文章は `data/claims.json` につなぐ
3. 結論が成り立つ条件を `scripts/conclusions.py` の `RULES` に1つ以上足す

## 蓄積用のテーブル

`data/observations.csv` は、あとで他の統計と組み合わせるための土台です。1行が1つの観測値です。

| 列 | 中身 | 例 |
|---|---|---|
| `indicator` | 指標ID。`統計名.項目名` | `hihogo.elderly_households` |
| `area` | 地域コード。全国は `00000`、それ以外は全国地方公共団体コード | `00000` |
| `period` | 時点。月次は `YYYY-MM`、年次は `YYYY`、年度は `FYYYYY` | `2026-08` |
| `value` | 値 | `900635` |
| `unit` | 単位 | `世帯` |
| `source` | 出典のURL | |
| `fetched_at` | 取得日 | `2026-11-20` |

新しい統計を足すときも、この形に揃えて行を足します。指標・地域・時点の3つが共通の鍵になるので、
SQLiteやDuckDBにそのまま読み込んで結合できます。

```
sqlite3 society.db ".import --csv data/observations.csv observations"
```

過去分は、Actionsの「データ更新」を手動実行するときに `backfill` に月数を入れると遡って蓄積できます。

## 数字の扱い

- 出典はページ下部に明記しています。二次情報で確認した数字は、その旨を書いています。
- 数字の誤りに気づいた方は、Issueでお知らせください。

## 書き方の決まり

読まれなければ意味がないので、問いのページは短く保つ。

- **要約ページ(`nenkin/` など)**: 本文は800字まで。結論は100字まで。表か図は1つ。見出しは、ふだんの言葉で書く
- **流れ**: 問い → 結論 → いくら足りないか → なぜ暮らせているか → できること → くわしく見る
- **くわしいデータ(`kuwashiku/`)**: 根拠、内訳、注意点、出典はこちらに置く。要約には持ち込まない
- **数字の扱い**: 差の大きいもの(家賃など)に平均を使わない。場合を分けるか、分布で見せる。計算で出した数字は、計算だと書く
- **何が言えて、何が言えないか**を、数字のそばに書く
