// 折れ線グラフ。lineChart(置き場所, {title, unit, digits, max, step, from, to, series:[{name, cls, dash, parts:[[[年,値],...]], mark:[年,...]}]})
{
const NS = 'http://www.w3.org/2000/svg';
const svgEl = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
const htmlEl = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
window.lineChart = (box, c) => {
  const show = (v) => v.toFixed(c.digits) + c.unit;
  const points = c.series.map((s) => new Map(s.parts.flat()));
  const years = [...new Set(points.flatMap((m) => [...m.keys()]))].sort((a, b) => a - b);
  const keys = htmlEl('div', 'lc-keys'), plot = htmlEl('div', 'lc-plot'), tip = htmlEl('div', 'lc-tip'), more = htmlEl('details', 'lc-table');
  c.series.forEach((s) => { const k = htmlEl('span'); k.append(htmlEl('i', s.cls), s.name); keys.append(k); });
  // 数字の表
  const table = htmlEl('table'), head = htmlEl('tr'), body = htmlEl('tbody'), top = htmlEl('thead'), wrap = htmlEl('div', 'scroll');
  head.append(htmlEl('th', '', '年'), ...c.series.map((s) => htmlEl('th', 'num', s.name))); top.append(head);
  body.append(...years.map((y) => { const tr = htmlEl('tr'); tr.append(htmlEl('td', '', String(y)), ...points.map((m) => htmlEl('td', 'num', m.has(y) ? show(m.get(y)) : '−'))); return tr; }));
  table.append(top, body); wrap.append(table); more.append(htmlEl('summary', '', '数字の表を見る'), wrap);
  box.replaceChildren(htmlEl('h3', '', c.title), ...(c.series.length > 1 ? [keys] : []), plot, more);
  const draw = () => {
    const W = Math.max(260, plot.clientWidth || 640), H = c.height || 250, L = 34, R = c.right || 52, T = 18, B = 26;
    const x = (y) => L + (y - c.from) / (c.to - c.from) * (W - L - R), yy = (v) => T + (1 - v / c.max) * (H - T - B);
    const svg = svgEl('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: 'img', tabindex: 0, 'aria-label': c.title + '。' + c.series.map((s, i) => { const l = [...points[i]], a = l[0], b = l[l.length - 1]; return `${s.name}は${a[0]}年${show(a[1])}、${b[0]}年${show(b[1])}`; }).join('。') });
    for (let v = 0; v <= c.max; v += c.step) { svg.append(svgEl('line', { x1: L, x2: W - R, y1: yy(v), y2: yy(v), class: 'lc-grid' }), svgEl('text', { x: L - 6, y: yy(v) + 4, class: 'lc-ax', 'text-anchor': 'end' }, String(v))); }
    const gap = W < 420 ? 20 : 10;
    for (let y = Math.ceil(c.from / 10) * 10; y <= c.to; y += gap) svg.append(svgEl('text', { x: x(y), y: H - 6, class: 'lc-ax', 'text-anchor': 'middle' }, y + '年'));
    if (c.split) svg.append(svgEl('line', { x1: x(c.split[0]), x2: x(c.split[0]), y1: T, y2: H - B, class: 'lc-split' }), svgEl('text', { x: x(c.split[0]) + 6, y: T + 15, class: 'lc-ax' }, c.split[1]));
    const cross = svgEl('line', { y1: T, y2: H - B, class: 'lc-cross', visibility: 'hidden' }); svg.append(cross);
    c.series.forEach((s, i) => {
      s.parts.forEach((part) => {
        for (let k = 1; k < part.length; k++) { const [a, b] = [part[k - 1], part[k]]; svg.append(svgEl('line', { x1: x(a[0]), y1: yy(a[1]), x2: x(b[0]), y2: yy(b[1]), class: 'lc-line ' + s.cls + (b[0] - a[0] > (s.every || 1) ? ' lc-dash' : '') })); }
        if (s.dots) part.forEach(([y, v]) => svg.append(svgEl('circle', { cx: x(y), cy: yy(v), r: 2.5, class: 'lc-dot ' + s.cls })));
      });
      const last = s.parts[s.parts.length - 1], end = last[last.length - 1];
      svg.append(svgEl('circle', { cx: x(end[0]), cy: yy(end[1]), r: 4.5, class: 'lc-dot ' + s.cls }), svgEl('text', { x: x(end[0]) + 8, y: yy(end[1]) + 5, class: 'lc-num' }, (s.tail ? s.tail + ' ' : '') + show(end[1])));
      (s.mark || []).forEach(([y, below]) => { const v = points[i].get(y); svg.append(svgEl('circle', { cx: x(y), cy: yy(v), r: 4.5, class: 'lc-dot ' + s.cls }), svgEl('text', { x: x(y), y: yy(v) + (below ? 20 : -10), class: 'lc-num', 'text-anchor': x(y) < L + 20 ? 'start' : 'middle' }, show(v))); });
    });
    let at = years.length - 1;
    const point = (k) => {
      at = Math.min(years.length - 1, Math.max(0, k)); const y = years[at];
      cross.setAttribute('x1', x(y)); cross.setAttribute('x2', x(y)); cross.setAttribute('visibility', 'visible');
      tip.replaceChildren(htmlEl('b', '', y + '年'), ...c.series.map((s, i) => { const r = htmlEl('span'); r.append(htmlEl('i', s.cls), htmlEl('strong', '', points[i].has(y) ? show(points[i].get(y)) : 'なし'), ' ' + s.name); return r; }));
      tip.hidden = false; tip.style.left = Math.min(Math.max(x(y) - 85, 0), W - 175) + 'px';
    };
    const hide = () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); };
    const near = (e) => { const px = e.clientX - svg.getBoundingClientRect().left; let k = 0; years.forEach((y, j) => { if (Math.abs(x(y) - px) < Math.abs(x(years[k]) - px)) k = j; }); point(k); };
    svg.addEventListener('pointermove', near); svg.addEventListener('pointerdown', near); svg.addEventListener('pointerleave', hide); svg.addEventListener('blur', hide);
    svg.addEventListener('focus', () => point(at));
    svg.addEventListener('keydown', (e) => { if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); point(at + (e.key === 'ArrowLeft' ? -1 : 1)); } });
    tip.hidden = true; plot.replaceChildren(svg, tip);
  };
  draw();
  let width = plot.clientWidth;
  window.addEventListener('resize', () => { if (plot.clientWidth !== width) { width = plot.clientWidth; draw(); } });
};
}
