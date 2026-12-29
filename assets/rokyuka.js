// 老朽化のページの図と表。rokyuka(置き場所を含む要素, data/rokyuka.json の中身)
{
const NS = 'http://www.w3.org/2000/svg';
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids); return e; };
const svgEl = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
const width = (v, max) => { const i = el('i'); i.style.width = (v / max * 100) + '%'; return i; };
const tint = [12, 28, 46, 68, 88];
const shade = (step, hue = 'c0') => `color-mix(in oklab, var(--${hue}) ${tint[step]}%, var(--bg))`;
const paint = (e, step, hue) => { e.style.background = shade(step, hue); e.classList.toggle('d', step > 3); };
const swatches = (m) => m.key.map((t, i) => { const s = el('i'); paint(s, i, m.hue); return el('span', '', s, t); });
// 選んだ県のすぐ近くに、名前と数字を出す。stage は position:relative の枠、at は県の形かマス
const placeTip = (stage, tip, at, name, ...lines) => {
  tip.replaceChildren(el('b', '', name), ...lines.map((t) => el('span', '', t))); tip.hidden = false;
  const s = stage.getBoundingClientRect(), a = at.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight, mid = a.left - s.left + a.width / 2;
  const above = a.top - s.top - h - 8, below = a.bottom - s.top + 8;
  tip.style.left = Math.max(0, Math.min(mid - w / 2, s.width - w)) + 'px';
  tip.style.top = (above >= 0 || below + h > s.height ? Math.max(0, above) : below) + 'px';
};
const onResize = (box, f) => { let w = box.clientWidth; window.addEventListener('resize', () => { if (box.clientWidth && box.clientWidth !== w) { w = box.clientWidth; f(); } }); };
const HOW = '県に触れるか押すと、枠がついて、すぐ近くに数字が出ます。';

// 1人当たりや割合は、元の数から計算する
const left = (k) => (k.need - k.started) / k.pop * 1e4;
const start = (k) => k.started / k.need * 100;
const metrics = {
  change: { name: '人口の減り方', how: '色が濃い県ほど、人口が大きく減っています。', say: (k) => `5年で${Math.abs(k.change).toFixed(1)}%${k.change > 0 ? '増えた' : '減った'}`, of: (k) => k.change, cut: [-1, -3, -5, -7], up: false, key: ['1%未満の減り、または増加', '1〜3%減った', '3〜5%減った', '5〜7%減った', '7%以上減った'] },
  left: { name: '手つかずの橋(1万人当たり)', how: '色が濃い県ほど、手つかずの橋が多い県です。', say: (k) => `1万人当たり${left(k).toFixed(1)}橋`, of: left, cut: [0.5, 1.5, 3, 5], up: true, key: ['0.5橋未満', '0.5〜1.5橋', '1.5〜3橋', '3〜5橋', '5橋以上'] },
  start: { name: '修繕に着手した割合', how: '色が濃い県ほど、着手が進んでいない県です。', say: (k) => `着手 ${start(k).toFixed(0)}%`, of: start, cut: [80, 70, 60, 50], up: false, key: ['80%以上', '70〜80%', '60〜70%', '50〜60%', '50%未満'] },
  pipe: { name: '40年を超えた水道管', how: '色が濃い県ほど、古い水道管の割合が高い県です。', say: (k) => `古い管 ${k.pipe_old.toFixed(1)}%`, of: (k) => k.pipe_old, cut: [18, 22, 26, 30], up: true, key: ['18%未満', '18〜22%', '22〜26%', '26〜30%', '30%以上'] },
};
const stepOf = (m, v) => m.cut.filter((c) => (m.up ? v >= c : m === metrics.start ? v < c : v <= c)).length;

const drawMap = (box, m, ken, pick) => {
  const grid = el('div', 'grid'), key = el('div', 'key');
  m.key.forEach((t, i) => { const s = el('i'); paint(s, i); key.append(el('span', '', s, t)); });
  grid.append(key);
  ken.forEach((k) => {
    const b = el('button', '', k.short.length > 2 ? k.short.slice(0, 2) : k.short);
    b.type = 'button'; b.tabIndex = -1; b.dataset.k = k.name; b.title = k.name; b.setAttribute('aria-label', k.name);
    b.style.gridColumn = k.at[0] + 1; b.style.gridRow = k.at[1] + 1;
    paint(b, stepOf(m, m.of(k)));
    b.addEventListener('click', () => pick(k.name)); b.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') pick(k.name); });
    grid.append(b);
  });
  const tip = el('div', 'maptip'); tip.hidden = true; grid.append(tip);
  box.point = (name) => { const b = grid.querySelector(`[data-k="${name}"]`); placeTip(grid, tip, b, name, m.say(ken.find((k) => k.name === name))); };
  box.replaceChildren(el('h3', '', m.name), el('p', 'how', m.how), grid);
};

// 県の形の地図。色で見る数字を、押して切り替える
const per = (v, k, n) => v / k.pop * n;
const prefMap = (box, d, o) => {
  if (!d.map) return;
  const [W, H] = d.map.size, modes = o.modes, choices = o.levels ? el('div', 'levels') : el('div', 'tabs'), how = el('p', 'how'), stage = el('div', 'stage'), tip = el('div', 'maptip'), key = el('div', 'keyrow'), note = el('p', 'muted'), read = el('p', 'read'), sel = el('select'), lab = el('label', '', '都道府県の名前でも選べます ');
  read.setAttribute('aria-live', 'polite'); lab.htmlFor = sel.id = o.id;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'japan', role: 'img', 'aria-label': o.label + '県ごとの数字は、下の選択で読めます。' }), shape = {};
  let now = o.start, view = o.first;
  const pick = (n) => {
    now = n; sel.value = n; edge.setAttribute('d', d.map.shapes[n]);
    const k = d.ken.find((x) => x.name === n), m = modes[view], v = m.of(k), at = v === 0 ? `0の県は${d.ken.filter((x) => m.of(x) === 0).length}つ` : `多いほうから${1 + d.ken.filter((x) => m.of(x) > v).length}番目`;
    placeTip(stage, tip, shape[n], n, m.say(k), at);
    read.replaceChildren(el('strong', '', n), ': ' + (o.text ? o.text(k) : `${m.text(k)} ${at}です。`));
  };
  d.ken.forEach((k) => { const s = svgEl('path', { d: d.map.shapes[k.name] }); s.addEventListener('click', () => pick(k.name)); s.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') pick(k.name); }); shape[k.name] = s; svg.append(s); const p = el('option', '', k.name); p.value = k.name; sel.append(p); });
  const edge = svgEl('path', { class: 'edge' }); svg.append(edge, svgEl('path', { d: `M4 ${d.map.inset[1]}H${d.map.inset[0]}V6`, class: 'inset' }));
  // 数の多い所から描き、小さい丸が大きい丸に隠れないようにする
  const spots = svgEl('g', { class: 'spots' }), spotKey = el('div', 'spotkey'), R = (c) => 2 + 1.8 * Math.sqrt(c);
  if (o.dots) {
    [...o.dots.at].sort((a, b) => b[2] - a[2]).forEach(([, , c, x, y]) => spots.append(svgEl('circle', { cx: x, cy: y, r: R(c) })));
    svg.insertBefore(spots, edge);
    spotKey.append(el('b', '', o.dots.title), ...o.dots.sizes.map((c) => { const q = R(c) + 1, g = svgEl('svg', { viewBox: `${-q} ${-q} ${2 * q} ${2 * q}`, 'aria-hidden': 'true' }); g.append(svgEl('circle', { r: R(c) })); g.dataset.w = 2 * q / W; return el('span', '', g, c + '橋'); }), el('p', '', o.dots.note));
  }
  const spotFit = () => { const w = stage.clientWidth || 640; spotKey.querySelectorAll('svg').forEach((g) => { g.style.width = g.style.height = g.dataset.w * w + 'px'; }); };
  const show = (v) => {
    view = v; const m = modes[v];
    choices.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.v === v));
    d.ken.forEach((k) => { shape[k.name].style.fill = shade(m.cut.filter((c) => m.of(k) >= c).length, m.hue); });
    how.textContent = m.how + HOW; key.replaceChildren(el('b', '', `「${m.name}」の色分け(区切りは、${o.levels ? '段階' : '選んだもの'}ごとに違います)`), ...swatches(m)); note.textContent = m.note || ''; note.hidden = !m.note; spots.style.display = m.dots ? '' : 'none'; spotKey.hidden = !m.dots; pick(now);
  };
  for (const v in modes) { const b = el('button', o.levels ? 'level' : '', ...(o.levels ? o.levels(modes[v]) : [modes[v].name])); b.type = 'button'; b.dataset.v = v; b.addEventListener('click', () => show(v)); choices.append(b); }
  sel.addEventListener('change', () => pick(sel.value)); lab.append(sel); stage.append(svg, tip);
  box.style.cssText = 'display:flex;flex-direction:column;gap:12px';
  box.append(choices, how, key, spotKey, stage, note, el('div', 'pick', lab), read); show(o.first); spotFit(); onResize(stage, () => { spotFit(); pick(now); });
};
// 直すべき橋1つ当たりの、国の補助事業の額(百万円)と、直し終えた割合(%)
const money = (k) => k.repair / k.need, fixed = (k) => k.done / k.need * 100, yen = (v) => (Math.round(v * 10) * 10).toLocaleString() + '万円';
const rankList = (title, rows, cls) => { const top = rows[0][1]; return el('div', 'rank ' + cls, el('h3', '', title), ...rows.map(([n, v, t]) => el('div', 'r', el('span', '', n), el('span', 'b', width(v, top)), el('b', '', t)))); };

const parts = {
  danger(box, d) {
    const top = Math.max(...d.danger.map((k) => (k.early + k.urgent) / k.of)), num = (n) => n.toLocaleString();
    box.className = 'danger';
    d.danger.forEach((k) => { const s = (k.early + k.urgent) / k.of; box.append(el('div', 'dg', el('p', '', el('b', '', k.name), ` ${num(k.of)}のうち`), el('div', 'bar', width(s, top)), el('p', '', el('strong', '', num(k.early + k.urgent)), ` (${(s * 100).toFixed(0)}%)。このうち緊急は${num(k.urgent)}`))); });
  },
  future(box, d) { lineChart(box, d.lines.future); },
  per(box, d) {
    prefMap(box, d, { id: 'ken-per', first: 'all', start: '島根県', label: '日本地図。1人当たりの橋の数は、中国、四国、九州の北部、東北などで多く、東京、神奈川、大阪で少ない。', modes: {
      all: { name: '橋の数', of: (k) => per(k.bridges, k, 1e3), cut: [3, 6, 9, 13], key: ['3橋未満', '3〜6橋', '6〜9橋', '9〜13橋', '13橋以上'], how: '色が濃い県ほど、1人で支える橋が多い県です。', note: '人口千人当たりの橋の数です。', say: (k) => `千人当たり${per(k.bridges, k, 1e3).toFixed(1)}橋`, text: (k) => `人口千人当たり${per(k.bridges, k, 1e3).toFixed(1)}橋。` },
      soon: { name: '5年以内に直す橋', of: (k) => per(k.soon, k, 1e4), cut: [2, 4, 7, 11], key: ['2橋未満', '2〜4橋', '4〜7橋', '7〜11橋', '11橋以上'], how: '色が濃い県ほど、5年以内に直す橋の1人分が多い県です。', note: '人口1万人当たりの「5年以内」の橋の数です。', say: (k) => `1万人当たり${per(k.soon, k, 1e4).toFixed(1)}橋`, text: (k) => `人口1万人当たり${per(k.soon, k, 1e4).toFixed(1)}橋。` },
    } });
  },
  rank(box, d) {
    const top = (f, s) => [...d.ken].sort((a, b) => f(b) - f(a)).slice(0, 7).map((k) => [k.short, f(k), s(f(k))]);
    box.className = 'ranks';
    box.append(rankList('数が多い県', top((k) => k.soon, (v) => v.toLocaleString() + '橋'), ''), rankList('1万人当たりで多い県', top((k) => per(k.soon, k, 1e4), (v) => v.toFixed(1) + '橋'), 's1'));
  },
  // お金と修繕の進み方を、同じ47都道府県で並べる
  moneytop(box, d) {
    const top = (f, s) => [...d.ken].sort((a, b) => f(b) - f(a)).slice(0, 10).map((k) => [k.short, f(k), s(f(k))]);
    box.className = 'ranks';
    box.append(rankList('直すべき橋1つ当たりのお金', top(money, yen), ''), rankList('直し終えた割合', top(fixed, (v) => v.toFixed(0) + '%'), 's1'));
  },
  money(box, d) {
    const place = (f) => (k) => 1 + d.ken.filter((x) => f(x) > f(k)).length + '番目', a = place(money), b = place(fixed);
    box.append(table(['都道府県', '直すべき橋1つ当たりのお金', 'お金の順番', '直し終えた割合', '割合の順番', '補助事業の額', '直すべき橋'], [...d.ken].sort((x, y) => money(y) - money(x)).map((k) => [k.name, yen(money(k)), a(k), fixed(k).toFixed(0) + '%', b(k), (k.repair / 100).toFixed(0) + '億円', k.need.toLocaleString()])));
  },
  pipes(box, d) {
    prefMap(box, d, { id: 'ken-pipes', first: 'each', start: '島根県', label: '日本地図。1人当たりの水道管は、島根、岩手、鹿児島、秋田、長野などで長く、東京、大阪、神奈川で短い。古い下水道管の割合は、大阪と東京で高い。', modes: {
      each: { name: '1人当たりの水道管', of: (k) => per(k.pipe_km, k, 1e3), cut: [4, 6, 8, 10], key: ['4m未満', '4〜6m', '6〜8m', '8〜10m', '10m以上'], how: '色が濃い県ほど、1人で支える水道管が長い県です。', note: '水道管の長さを人口で割りました。', say: (k) => `1人当たり${per(k.pipe_km, k, 1e3).toFixed(1)}m`, text: (k) => `水道管は1人当たり${per(k.pipe_km, k, 1e3).toFixed(1)}m。` },
      old: { name: '古い水道管の長さ', of: (k) => k.pipe_km * k.pipe_old / 100, cut: [2000, 3000, 4500, 7000], key: ['2千km未満', '2千〜3千km', '3千〜4千5百km', '4千5百〜7千km', '7千km以上'], how: '色が濃い県ほど、古い水道管が長い県です。', say: (k) => `約${(Math.round(k.pipe_km * k.pipe_old / 1e4) * 100).toLocaleString()}km`, note: '40年を超えた水道管の長さです。管の長さに、古い管の割合をかけて計算しました。', text: (k) => `40年を超えた水道管は約${(Math.round(k.pipe_km * k.pipe_old / 1e4) * 100).toLocaleString()}km(${k.pipe_old.toFixed(1)}%)。` },
      sewer: { name: '古い下水道管の割合', of: (k) => k.sewer_old, cut: [2, 4, 7, 10], key: ['2%未満', '2〜4%', '4〜7%', '7〜10%', '10%以上'], how: '色が濃い県ほど、古い下水道管の割合が高い県です。', say: (k) => `古い管 ${k.sewer_old < .1 && k.sewer_old > 0 ? '0.1%未満' : k.sewer_old.toFixed(1) + '%'}`, note: '50年を超えた下水道管の割合です。県ごとの長さは、公表された資料で確かめられませんでした。', text: (k) => `50年を超えた下水道管は${k.sewer_old < .1 && k.sewer_old > 0 ? '0.1%未満' : k.sewer_old.toFixed(1) + '%'}。` },
    } });
  },
  japan(box, d) {
    if (!d.map) return;
    const M = d.map, sum = (f) => d.ken.reduce((t, k) => t + f(k), 0), total = sum((k) => k.bridges), num = (n) => n.toLocaleString() + '橋';
    const urgent = {}; M.urgent.forEach(([p, , c]) => { urgent[p] = (urgent[p] || 0) + c; }); for (const p in M.urgent_pref) urgent[p] = (urgent[p] || 0) + M.urgent_pref[p];
    const count = (n) => n < 10000 ? num(n) : '約' + (Math.round(n / 1000) / 10).toFixed(1).replace('.0', '') + '万橋';
    const stage = (name, text, of, cut, key, hue) => ({ name, text, of, cut, key, hue, say: (k) => `${name} ${num(of(k))}`, how: hue ? `青が濃い県ほど、「${name}」の橋が多い県です。` : `色が濃い県ほど、「${name}」の橋が多い県です。` });
    const modes = {
      now: stage('すぐ', '危険、または使えない。多くは通行止め', (k) => urgent[k.name] || 0, [1, 5, 10, 20], ['なし', '1〜4橋', '5〜9橋', '10〜19橋', '20橋以上']),
      soon: stage('5年以内', '次の点検までに直す目安', (k) => k.soon, [300, 700, 1200, 2000], ['300橋未満', '300〜700橋', '700〜1,200橋', '1,200〜2,000橋', '2,000橋以上']),
      later: stage('傷み始め', '今は使える。早めに手入れしたい', (k) => k.later, [3000, 6000, 9000, 12000], ['3千橋未満', '3千〜6千橋', '6千〜9千橋', '9千〜1万2千橋', '1万2千橋以上']),
      fine: stage('問題なし', '今のところ、傷みは支障なし', (k) => k.fine, [2500, 4500, 7000, 10000], ['2千5百橋未満', '2千5百〜4千5百橋', '4千5百〜7千橋', '7千〜1万橋', '1万橋以上'], 'c1'),
    };
    modes.now.dots = true;
    modes.now.note = '「なし」は、緊急と判定されてまだ直し終えていない橋が、国の一覧にないという意味です。危ない橋がないという意味ではありません。県の数には、県内の市町村が受け持つ橋も入っています。';
    modes.fine.note = 'この段階だけは、直さなくてよい橋です。取り違えないように、青で示しています。';
    prefMap(box, d, {
      id: 'ken-japan', first: 'soon', start: '長野県', modes, label: '日本地図。直すべき橋は全国にあり、長野、北海道、新潟、福島、岡山などで数が多い。',
      dots: { at: M.urgent, sizes: [1, 5, 10], title: '丸の大きさは、「すぐ」の橋の数です', note: `丸は、市役所や町村役場の位置です。橋の場所ではありません。県などが受け持つ${Object.values(M.urgent_pref).reduce((a, b) => a + b, 0)}橋は、丸に入れていません。` },
      levels: (m) => { const n = sum(m.of), bar = el('span', 'bar', width(n, total)); if (m.hue) bar.firstChild.style.background = `var(--${m.hue})`; return [el('b', '', m.name), el('span', 'n', count(n)), bar, el('span', 'tx', m.text)]; },
      text: (k) => {
        const u = M.urgent.filter((x) => x[0] === k.name).sort((a, b) => b[2] - a[2]), pc = (n, i) => `(${(n / k.bridges * 100).toFixed(i)}%)`;
        return `すぐ ${num(urgent[k.name] || 0)}、5年以内 ${num(k.soon)}${pc(k.soon, 1)}、傷み始め ${num(k.later)}${pc(k.later, 0)}、問題なし ${num(k.fine)}${pc(k.fine, 0)}。${u.length ? '「すぐ」の橋がある所: ' + u.slice(0, 5).map((x) => x[1] + x[2]).join('、') + (u.length > 5 ? 'など' : '') + '。' : ''}`;
      },
    });
  },
  kinds(box, d) {
    box.className = 'two';
    box.append(el('span', 'hd', '施設'), el('span', 'hd', '2025年'), el('span', 'hd', '2040年'));
    d.kinds.forEach((k) => box.append(el('span', '', k.name),
      el('div', 'c s1', el('span', '', width(k.now, 100)), el('b', '', k.now + '%')),
      el('div', 'c', el('span', '', width(k.y2040, 100)), el('b', '', k.y2040 + '%'))));
  },
  rate(box, d) { box.append(table(['施設', '使い終えた割合'], d.rate.map(([n, v]) => [n, v.toFixed(1) + '%']))); },
  school(box, d) {
    box.className = 'two';
    box.append(el('span', 'hd', '工事の種類'), el('span', 'hd', 'まったく進んでいない'), el('span', 'hd', 'すべて終えた'));
    d.school.forEach((s) => { const all = s.n.reduce((a, b) => a + b, 0), p = (i) => s.n[i] / all * 100; box.append(el('span', '', s.name),
      el('div', 'c', el('span', '', width(p(0), 100)), el('b', '', p(0).toFixed(0) + '%')),
      el('div', 'c s1', el('span', '', width(p(5), 100)), el('b', '', p(5).toFixed(0) + '%'))); });
  },
  size(box, d) {
    const top = Math.max(...d.size.map((s) => s.bridges));
    box.className = 'two';
    box.append(el('span', 'hd', '町の人口'), el('span', 'hd', '千人当たりの橋の数'), el('span', 'hd', '傷んだ橋の修繕を終えた割合'));
    d.size.forEach((s) => box.append(el('span', '', s.name),
      el('div', 'c', el('span', '', width(s.bridges, top)), el('b', '', s.bridges.toFixed(1))),
      el('div', 'c s1', el('span', '', width(s.done, 100)), el('b', '', s.done + '%'))));
  },
  map(box, d) {
    const one = el('div', 'map'), two = el('div', 'map'), tabs = el('div', 'tabs'), read = el('p', 'read'), sel = el('select'), lab = el('label', '', '都道府県を選ぶ ');
    read.setAttribute('aria-live', 'polite');
    let now = '秋田県', view = 'left';
    const pick = (name) => {
      now = name; sel.value = name;
      const k = d.ken.find((x) => x.name === name);
      box.querySelectorAll('.grid button').forEach((b) => b.classList.toggle('on', b.dataset.k === name)); [one, two].forEach((m) => m.point(name));
      read.replaceChildren(el('strong', '', name), `: 人口は5年で${Math.abs(k.change).toFixed(1)}%${k.change > 0 ? '増えました' : '減りました'}。早めの修繕が必要とされた橋${k.need.toLocaleString()}のうち、着手は${start(k).toFixed(0)}%です。手つかずの橋は、1万人当たり${left(k).toFixed(1)}橋です。40年を超えた水道管は${k.pipe_old.toFixed(1)}%です。`);
    };
    d.ken.forEach((k) => { const o = el('option', '', k.name); o.value = k.name; sel.append(o); });
    sel.id = 'ken'; sel.addEventListener('change', () => pick(sel.value)); lab.append(sel);
    const show = (v) => { view = v; tabs.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.v === v)); drawMap(two, metrics[v], d.ken, pick); pick(now); };
    ['left', 'start', 'pipe'].forEach((v) => { const b = el('button', '', metrics[v].name); b.type = 'button'; b.dataset.v = v; b.addEventListener('click', () => show(v)); tabs.append(b); });
    drawMap(one, metrics.change, d.ken, pick);
    box.append(el('p', 'muted', HOW + '右の地図に出すものを選べます。狭い画面では下の地図です。'), tabs, el('div', 'maps', one, two), el('div', 'pick', lab), read);
    box.style.cssText = 'display:flex;flex-direction:column;gap:12px';
    show(view); onResize(box, () => pick(now));
  },
  scatter(box, d) {
    const names = ['秋田', '埼玉', '長崎', '岐阜', '東京', '高知', '兵庫'];
    const plot = el('div', 'sc'), tip = el('div', 'lc-tip'); tip.hidden = true;
    box.append(plot);
    const draw = () => {
      const W = Math.max(270, plot.clientWidth || 640), H = 320, L = 40, R = 24, T = 14, B = 44;
      const x = (v) => L + (v + 9) / 11 * (W - L - R), y = (v) => T + (90 - v) / 50 * (H - T - B);
      const svg = svgEl('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'img', tabindex: 0, 'aria-label': '横は人口の5年間の増減、縦は修繕に着手した割合。47都道府県の点は右上がりにわずかに寄るが、ばらつきが大きい。数字は下の表にあります。' });
      for (let v = 40; v <= 90; v += 10) svg.append(svgEl('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'lc-grid' }), svgEl('text', { x: L - 6, y: y(v) + 4, class: 'lc-ax', 'text-anchor': 'end' }, v + '%'));
      for (let v = -8; v <= 2; v += 2) svg.append(svgEl('text', { x: x(v), y: H - B + 18, class: 'lc-ax', 'text-anchor': 'middle' }, (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v) + '%'));
      svg.append(svgEl('text', { x: L + (W - L - R) / 2, y: H - 6, class: 'lc-ax', 'text-anchor': 'middle' }, '人口の増減(2020年から2025年)'));
      const dots = d.ken.map((k) => { const c = svgEl('circle', { cx: x(k.change), cy: y(start(k)), r: 5.5 }); svg.append(c); return c; });
      d.ken.forEach((k) => { if (!names.includes(k.short)) return; const end = x(k.change) > W - 60; svg.append(svgEl('text', { x: x(k.change) + (end ? -9 : 9), y: y(start(k)) + 4, class: 'lc-num', 'text-anchor': end ? 'end' : 'start' }, k.short)); });
      let at = 0;
      const point = (i) => { at = i; const k = d.ken[i]; dots.forEach((c, j) => c.classList.toggle('on', j === i)); tip.replaceChildren(el('b', '', k.name), el('span', '', `人口 ${k.change > 0 ? '+' : ''}${k.change.toFixed(1)}%`), el('span', '', `着手 ${start(k).toFixed(0)}%`)); tip.hidden = false; tip.style.left = Math.min(Math.max(x(k.change) - 85, 0), W - 175) + 'px'; tip.style.top = (y(start(k)) > H / 2 ? y(start(k)) - 100 : y(start(k)) + 14) + 'px'; };
      const near = (e) => { const r = svg.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top; let b = 0, m = 1e9; d.ken.forEach((k, i) => { const q = (x(k.change) - px) ** 2 + (y(start(k)) - py) ** 2; if (q < m) { m = q; b = i; } }); point(b); };
      const hide = () => { tip.hidden = true; dots.forEach((c) => c.classList.remove('on')); };
      svg.addEventListener('pointermove', near); svg.addEventListener('pointerdown', near); svg.addEventListener('pointerleave', hide); svg.addEventListener('blur', hide); svg.addEventListener('focus', () => point(at));
      svg.addEventListener('keydown', (e) => { if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); point((at + (e.key === 'ArrowLeft' ? 46 : 1)) % 47); } });
      plot.replaceChildren(svg, tip);
    };
    draw(); let w = plot.clientWidth;
    window.addEventListener('resize', () => { if (plot.clientWidth && plot.clientWidth !== w) { w = plot.clientWidth; draw(); } });
  },
  owner(box, d) {
    box.append(table(['点検で「直すべき」とされた年度', ...d.owner.map((o) => o.name)], [2019, 2020, 2021, 2022, 2023].map((y, i) => [y + '年度', ...d.owner.map((o) => o.by[i] + '%')]).concat([['5年分の合計', ...d.owner.map((o) => o.start + '%')], ['直し終えた割合', ...d.owner.map((o) => o.done + '%')]])));
  },
  sizes(box, d) {
    box.append(table(['町の人口', '千人当たりの橋', '千人当たりの道路', '技術系の職員(平均)', '道路と橋の維持補修費(平均)', '修繕を終えた割合(平均)', '終えた割合が20%未満の町', '90%以上の町'], d.size.map((s) => [s.name, s.bridges.toFixed(1) + '橋', s.roads.toFixed(1) + 'km', s.eng.toFixed(1) + '人', s.budget.toFixed(1) + '億円', s.done + '%', s.slow.toFixed(1) + '%', s.fast.toFixed(1) + '%'])));
  },
  water(box, d) { box.append(table(['水道を使う人の数', '40年を超えた管', '1年に取り替えた管', '水1m³にかかる費用'], d.water.map((w) => [w.name, w.old.toFixed(1) + '%', w.renew.toFixed(2) + '%', Math.round(w.cost) + '円']))); },
  pit(box, d) { box.append(table(['町の人口', '下水道が原因の道路の陥没(管1,000km当たり)'], d.pit.map(([n, v]) => [n, v.toFixed(1) + '件']))); },
  kens(box, d) {
    box.append(table(['都道府県', '人口の増減', '早めの修繕が必要な橋', '着手', '完了', '手つかず(1万人当たり)', '40年超の水道管', '1年の取り替え'], [...d.ken].sort((a, b) => a.change - b.change).map((k) => [k.name, (k.change > 0 ? '+' : '−') + Math.abs(k.change).toFixed(1) + '%', k.need.toLocaleString(), start(k).toFixed(0) + '%', (k.done / k.need * 100).toFixed(0) + '%', left(k).toFixed(1), k.pipe_old.toFixed(1) + '%', k.pipe_renew.toFixed(1) + '%'])));
  },
  cost(box, d) { lineChart(box, d.lines.cost); },
  pipe(box, d) { lineChart(box, d.lines.pipe); },
  renew(box, d) { lineChart(box, d.lines.renew); },
};
const table = (head, rows) => {
  const tr = (cells, tag) => el('tr', '', ...cells.map((c, i) => el(tag, i ? 'num' : 'nowrap', c)));
  return el('div', 'scroll', el('table', '', el('thead', '', tr(head, 'th')), el('tbody', '', ...rows.map((r) => tr(r, 'td')))));
};
window.rokyuka = (root, d) => { root.querySelectorAll('[data-f]').forEach((e) => { if (e.dataset.f in d.facts) e.textContent = d.facts[e.dataset.f]; }); for (const k in parts) { const box = root.querySelector('#z-' + k); if (box && !box.childNodes.length) parts[k](box, d); } };
}
