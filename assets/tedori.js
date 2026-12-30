// 手元に残るお金: data/tedori.json から、残る額の棒、家計簿、くわしい表を描く
const tedori = (root, d) => {
  const at = (id) => root.querySelector('#' + id), el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
  const yen = (v) => Math.round(v).toLocaleString('ja-JP') + '円', signed = (v) => (v < 0 ? '−' : '+') + Math.abs(Math.round(v)).toLocaleString('ja-JP') + '円';
  const picked = d.types.map((t) => ({ ...t.groups.find((g) => g.g === t.pick), id: t.id, name: t.name }));
  const ITEMS = [['food', '食費'], ['home', '家賃や住まいの修理'], ['util', '電気、ガス、水道'], ['edu', '教育費'], ['med', '医療費'], ['move', '交通と通信'], ['other', 'そのほか(服、日用品、付き合いなど)'], ['loan', '住まいのローン返済']];
  const bars = at('t-left'), book = at('t-book');
  if (bars) {
    const min = Math.min(...picked.map((p) => p.left)), max = Math.max(...picked.map((p) => p.left)), span = max - min, pct = (v) => v / span * 100;
    const show = (p) => {
      bars.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.id === p.id));
      const dl = el('dl'), row = (a, b, cls) => dl.append(el('dt', a, cls), el('dd', b, cls));
      row('手取り(1か月)', yen(p.net), 'top');
      ITEMS.filter(([k]) => p[k]).forEach(([k, label]) => row(label, '−' + yen(p[k])));
      row(p.left < 0 ? '足りない額' : '残る額', signed(p.left), 'sum');
      book.replaceChildren(el('h3', p.name + 'の家計簿'), dl, el('p', p.band + '。約' + (p.hh >= 1e6 ? Math.round(p.hh / 1e4) : (p.hh / 1e4).toFixed(0)) + '万世帯。答えたのは約' + p.n.toLocaleString() + '世帯です。', 'muted'));
    };
    bars.replaceChildren(...picked.map((p) => {
      const b = el('button'), name = el('strong', p.name), track = el('span', null, 'track'), i = el('i', null, p.left < 0 ? 'minus' : '');
      b.type = 'button'; b.dataset.id = p.id; name.append(el('small', p.band));
      track.style.setProperty('--zero', pct(-min) + '%');
      i.style.left = pct((p.left < 0 ? p.left : 0) - min) + '%'; i.style.width = pct(Math.abs(p.left)) + '%';
      const row = el('span', null, 'row'); row.append(name, el('b', signed(p.left)));
      track.append(i); b.append(row, track); b.onclick = () => show(p);
      return b;
    }));
    show(picked[0]);
  }
  const table = (id, head, rows) => {
    const t = at(id); if (!t) return;
    const tr = el('tr'), thead = el('thead'), body = el('tbody');
    head.forEach((h, n) => tr.append(el('th', h, n ? 'num wrap' : '')));
    rows.forEach((r) => { const x = el('tr'); r.forEach((c, n) => x.append(el('td', c, n ? 'num' + (/^−/.test(c) && /円$/.test(c) && t.dataset.sign ? ' minus' : '') : ''))); body.append(x); });
    thead.append(tr); t.classList.add('data'); t.replaceChildren(thead, body);
  };
  table('k-book', ['', ...picked.map((p) => p.name + '、' + p.band)], [['手取り', (p) => yen(p.net)], ...ITEMS.map(([k, l]) => [l, (p) => p[k] == null ? '数字なし' : yen(p[k])]), ['残る額', (p) => signed(p.left)], ['答えた世帯', (p) => '約' + p.n.toLocaleString()]].map(([l, f]) => [l, ...picked.map(f)]));
  const box = at('k-groups');
  if (box) box.replaceChildren(...d.types.map((t) => {
    const w = el('div', null, 'scroll'), tb = el('table', null, 'data'), body = el('tbody'), head = el('thead'), hr = el('tr');
    ['年収', '残る額', '世帯の数', '答えた世帯'].forEach((h, n) => hr.append(el('th', h, n ? 'num' : ''))); head.append(hr);
    t.groups.forEach((g) => { const tr = el('tr'); tr.append(el('td', g.band.replace('すべての年収の平均', '全体の平均').replace('年収', '')), el('td', signed(g.left), 'num' + (g.left < 0 ? ' minus' : '')), el('td', '約' + (g.hh / 1e4).toFixed(g.hh < 1e5 ? 1 : 0) + '万', 'num'), el('td', '約' + g.n.toLocaleString() + (g.n < 100 ? '(少ない)' : ''), 'num')); body.append(tr); });
    tb.append(head, body); w.append(el('h3', t.name), tb); return w;
  }));
  table('k-elderly', ['', '手取り', '支出', '差'], d.elderly.map(([n, a, b]) => [n, yen(a), yen(b), signed(a - b)]));
  table('k-rent', ['', '世帯の数', '家賃や地代', '支出の全体'], d.rent.map(([a, b, hh, r, s]) => [a + '、' + b, '約' + Math.round(hh / 1e4) + '万', yen(r), yen(s)]));
};
