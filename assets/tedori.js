// 手元に残るお金: data/tedori.json から、残る額の棒、家計簿、くわしい表を描く
const tedori = (root, d) => {
  const at = (id) => root.querySelector('#' + id), el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
  const yen = (v) => Math.round(v).toLocaleString('ja-JP') + '円', signed = (v) => (v < 0 ? '−' : '+') + Math.abs(Math.round(v)).toLocaleString('ja-JP') + '円';
  const hh = (v) => '約' + (v / 1e4).toFixed(v < 1e6 ? 1 : 0).replace('.0', '') + '万';
  const ITEMS = [['food', '食費'], ['util', '電気、ガス、水道'], ['edu', '教育費'], ['med', '医療費'], ['move', '交通と通信'], ['other', 'そのほか(服、日用品、付き合いなど)']];
  // 住まいの行は、住まい方で変える。借りている人のローンのように、払う人がほとんどいない額を1行で出さない
  const live = (p) => [{ rent: '家賃など(いま住んでいる人の平均)', noloan: '住まい(家賃、修理など。ローン返済は入っていない)', mix: '住まい(家賃、修理、ローン返済をならした額)' }[p.kind], p.home + p.loan];
  const asked = (p) => '収入が約' + p.n_inc.toLocaleString() + '、支出が約' + p.n_sp.toLocaleString() + '世帯', both = (p) => '約' + p.n_inc.toLocaleString() + '、約' + p.n_sp.toLocaleString() + (Math.min(p.n_inc, p.n_sp) < 100 ? '(少ない)' : '');
  const bars = at('t-left');
  if (bars) {
    // 1行ずつ開け閉めでき、すぐ下にその家庭の家計簿が出る。いくつでも同時に開けて比べられる
    const min = Math.min(...d.books.map((p) => p.left)), max = Math.max(...d.books.map((p) => p.left)), pct = (v) => v / (max - min) * 100;
    const book = (p) => {
      // 収入、支出、差し引きに分ける。支出は、税と社会保険料、生活費で性質が違うので分けて出す。
      // 生活費は金額の大きい順で、中身が混ざる「そのほか」だけ最後に置く
      const box = el('div', null, 'book'), sum = (rows) => rows.reduce((t, [, v]) => t + v, 0);
      const part = (title, rows, last, cls = 'top') => { const dl = el('dl'); rows.forEach(([k, v]) => dl.append(el('dt', k), el('dd', yen(v)))); if (last) dl.append(el('dt', last[0], cls), el('dd', last[1], cls)); box.append(el('h4', title), dl); };
      const rest = ITEMS.at(-1), cost = [live(p), ...ITEMS.slice(0, -1).map(([k, label]) => [label, p[k]])].filter(([, v]) => v).sort((x, y) => y[1] - x[1]).concat([[rest[1], p[rest[0]]]]);
      const all = sum(p.inc), out = p.tax + sum(cost), life = p.kind === 'mix' ? '生活費と住まいのローン返済' : '生活費';
      part('収入(1年分を12で割った額)', p.inc, ['収入の合計', yen(all)]);
      part('支出 1: 税と社会保険料', [['税と社会保険料', p.tax]], ['手取り(収入の合計 − 税と社会保険料)', yen(all - p.tax)]);
      part('支出 2: ' + life + '(金額の大きい順)', cost, [life + 'の合計', yen(sum(cost))]);
      part('差し引き', [['収入の合計', all]], null);
      box.lastChild.append(el('dt', '支出の合計(1と2を足した額)'), el('dd', '−' + yen(out)), el('dt', p.left < 0 ? '足りない額' : '残る額', 'sum'), el('dd', signed(all - out), 'sum'));
      if (p.note) box.append(el('p', p.note, 'note'));
      box.append(el('p', hh(p.hh) + '世帯。答えたのは、' + asked(p) + 'です。', 'muted'));
      return box;
    };
    const out = [];
    d.books.forEach((p, n) => {
      if (!n || d.books[n - 1].group !== p.group) out.push(el('h3', p.group));
      const item = el('details'), head = el('summary'), name = el('strong', p.name), row = el('span', null, 'row'), track = el('span', null, 'track'), i = el('i', null, p.left < 0 ? 'minus' : '');
      item.id = 'b-' + p.id; item.open = n === 0; name.append(el('small', p.band));
      track.style.setProperty('--zero', pct(-min) + '%');
      i.style.left = pct((p.left < 0 ? p.left : 0) - min) + '%'; i.style.width = pct(Math.abs(p.left)) + '%';
      row.append(name, el('b', signed(p.left))); track.append(i); head.append(row, track); item.append(head, book(p));
      out.push(item);
    });
    bars.replaceChildren(...out);
    root.querySelectorAll('a[data-book]').forEach((a) => a.addEventListener('click', () => { at('b-' + a.dataset.book).open = true; }));
  }
  const pref = at('t-pref');
  if (pref) {
    // 47都道府県の順位。はじめは東京都と、上と下の5つだけ見せ、押すと全部出る
    const sort = at('p-sort'), all = at('p-all'), KEYS = [['a', '手取り'], ['ab', '食費や住まいを引くと'], ['abc', '通勤の時間も引くと']];
    const draw = () => {
      const key = sort.value, open = all.getAttribute('aria-expanded') === 'true', rows = key === 'north' ? d.pref : [...d.pref].sort((a, b) => a[key] - b[key]);
      const thead = el('thead'), hr = el('tr'), body = el('tbody');
      ['', ...KEYS.map(([, l]) => l)].forEach((h, n) => hr.append(el('th', h, n ? 'num wrap' : '')));
      const line = (r, cls) => { const tr = el('tr', null, cls); tr.append(el('td', r.name), ...KEYS.map(([k]) => el('td', r[k] + '位', 'num' + (k === key ? ' on' : '')))); body.append(tr); };
      const show = (n) => open || n < 5 || n >= rows.length - 5;
      // 見えている行に東京都がないときだけ、いちばん上に東京都を足す
      if (!show(rows.findIndex((r) => r.name === '東京都'))) line(rows.find((r) => r.name === '東京都'), 'mean');
      rows.forEach((r, n) => {
        if (show(n)) line(r, r.name === '東京都' ? 'mean' : null);
        else if (n === 5) { const tr = el('tr'), td = el('td', '間の' + (rows.length - 10) + '都道府県は、下のボタンで出ます', 'muted'); td.colSpan = 4; tr.append(td); body.append(tr); }
      });
      thead.append(hr); pref.replaceChildren(thead, body); all.textContent = open ? '上と下の5つだけにする' : '47都道府県を全部見る';
    };
    sort.addEventListener('change', draw);
    all.addEventListener('click', () => { all.setAttribute('aria-expanded', String(all.getAttribute('aria-expanded') !== 'true')); draw(); });
    draw();
  }
  const table = (id, head, rows) => {
    const t = at(id); if (!t) return;
    const tr = el('tr'), thead = el('thead'), body = el('tbody');
    head.forEach((h, n) => tr.append(el('th', h, n ? 'num wrap' : '')));
    rows.forEach((r) => { const x = el('tr'); r.forEach((c, n) => { const td = el('td', c, n ? 'num' + (/^−/.test(c) && /円$/.test(c) && t.dataset.sign ? ' minus' : '') : ''); td.dataset.l = head[n]; if (/^答えた世帯/.test(head[n])) td.classList.add('free'); x.append(td); }); body.append(x); });
    // 列が多い表は、狭い画面では1行ずつ縦に並べる
    thead.append(tr); t.classList.add('data'); if (head.length > 5) t.classList.add('stack'); t.replaceChildren(thead, body);
  };
  table('t-old', ['', '収入(税などを引く前)', '生活費', '差'], d.old_homes.slice(0, 3).map((r) => [r.name, yen(r.income), yen(r.spend), signed(r.left)]));
  table('k-old', ['', '収入(税などを引く前)', '生活費', '差', '世帯の数', '答えた世帯(収入、支出)'], d.old_homes.map((r) => [r.name, yen(r.income), yen(r.spend), signed(r.left), hh(r.hh), both(r)]));
  table('k-ages', ['', '手取り', '生活費とローン', '差', '世帯の数', '答えた世帯(収入、支出)'], d.ages.map((r) => [r.name, yen(r.net), yen(r.spend), signed(r.net - r.spend), hh(r.hh), both(r)]));
  table('k-homes', ['', '残る額', '手取り', '住まい', 'うちローン返済', 'ほかの支出', '世帯の数', '答えた世帯(収入、支出)'], d.homes.map((h) => [h.who + '、' + h.live, signed(h.left), yen(h.net), yen(h.home + h.loan), h.kind === 'loan' ? yen(h.loan) : 'なし', yen(h.spend - h.home), hh(h.hh), both(h)]));
  table('k-pref', ['', '残る額', '手取り', '支出', 'ローン返済'], [d.japan, ...[...d.pref].sort((a, b) => b.left - a.left)].map((r, n) => [(n ? n + '位 ' : '') + r.name, signed(r.left), yen(r.net), yen(r.spend), yen(r.loan)]));
  const box = at('k-groups');
  if (box) box.replaceChildren(...d.types.map((t) => {
    const w = el('div', null, 'scroll'), tb = el('table', null, 'data'), body = el('tbody'), head = el('thead'), hr = el('tr');
    ['年収', t.loan ? '残る額' : '残る額(ローンを払う前)', '世帯の数', '答えた世帯(収入、支出)'].forEach((h, n) => hr.append(el('th', h, n ? 'num wrap' : ''))); head.append(hr);
    t.groups.forEach((g) => { const tr = el('tr'); tr.append(el('td', g.band), el('td', signed(g.left), 'num' + (g.left < 0 ? ' minus' : '')), el('td', hh(g.hh), 'num'), el('td', both(g), 'num free')); body.append(tr); });
    tb.append(head, body); w.append(el('h3', t.name), tb); return w;
  }));
  if (d.shien) table('t-shien', ['', ...d.shien.groups.map((g) => g.name)], [['食費', 'food'], ['住まい', 'home'], ['電気、ガス、水道', 'util'], ['通信', 'tel'], ['4つの合計', 'total']].map(([l, k]) => [l, ...d.shien.groups.map((g) => yen(g[k]))]));
  if (d.rent) {
    // 65歳以上の一人暮らしがいま払っている家賃の平均と、募集中の家賃の差
    const gap = (v) => yen(Math.abs(v - d.rent.now65)) + (v > d.rent.now65 ? '高い' : '安い');
    table('t-rent', ['', '募集中の家賃', 'いまの平均より'], d.rent.rows.map((r) => [r.name, yen(r.apart), gap(r.apart)]));
    table('k-rent', ['', '募集中: アパート', '募集中: マンション', 'いま住む人'], d.rent.rows.map((r) => [r.name, yen(r.apart), yen(r.mansion), r.live ? yen(r.live) : 'なし']));
  }
};
