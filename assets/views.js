// 見られた回数の表示。数字は scripts/views.py が1日1回 GoatCounter から取り、data/views.json に保存したもの。
// 見る人のブラウザーは GoatCounter に数字を取りに行かない。ファイルを読めないときは何も出さない。
const VIEWS_BASE = document.currentScript.src;
const views = fetch(new URL('../data/views.json', VIEWS_BASE), { cache: 'no-cache' }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

// ページの番地は末尾のスラッシュを外した形(/society/nenkin)で入っている
window.viewCount = (path) => views.then((d) => d && d.pages[path.replace(/(index\.html)?\/*$/, '').replace(/\/+$/, '')]);

const viewsAsof = (iso) => { const [, y, m, d, h] = iso.match(/^(\d+)-(\d+)-(\d+)T(\d+)/).map(Number); return `${y}年${m}月${d}日${h}時の時点`; };

// data-views="page" はこのページ、data-views="TOTAL" はサイト全体の回数を入れる
document.querySelectorAll('[data-views]').forEach((el) => {
  const total = el.dataset.views === 'TOTAL';
  Promise.all([views, total ? null : window.viewCount(location.pathname)]).then(([d, n]) => {
    if (!d || (!total && n == null)) return;
    el.textContent = total
      ? `このサイトのページが見られた回数は、合わせて${d.total.toLocaleString()}回です(${viewsAsof(d.asof)}。1日1回更新)。`
      : ` ・ このページが見られた回数 ${n.toLocaleString()}回(${viewsAsof(d.asof)})`;
    el.hidden = false;
  });
});

// 「いつの数字か」の表示も、ここから全ページに付ける
(() => { const s = document.createElement('script'); s.src = new URL('asof.js', VIEWS_BASE); document.body.append(s); })();
