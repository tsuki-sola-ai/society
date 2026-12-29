// 「いつの数字か」を、すべてのページの下に同じ形で出す。中身は台帳(data/sources.json)と、確認待ちの一覧(data/todo.json)から作る。
// 新しいページは assets/views.js を読み込み、data/questions.json に出典の source_id を書けば、自動で付く。
(() => {
  const root = new URL('..', document.currentScript.src), page = location.href.split(/[?#]/)[0].replace(/index\.html$/, '');
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e; };
  const get = (name, none) => fetch(new URL('data/' + name, root)).then((r) => { if (!r.ok) throw new Error(name); return r.json(); }).catch((e) => { if (none) return none; throw e; });
  const seireki = (t) => t.replace(/令和(\d+)/g, (_, n) => 2018 + Number(n));
  const month = (ym) => ym.slice(0, 4) + '年' + Number(ym.slice(5)) + '月';
  const now = new Date().toISOString().slice(0, 7);
  const next = (s) => s.who === 'fixed' ? '変わらない記録' : s.months.length === 12 ? '毎月' : !s.next ? '新しい版が出たとき' : s.next <= now ? '新しい版を確認中' : month(s.next) + 'ごろ';
  Promise.all([get('questions.json'), get('sources.json'), get('todo.json', { sola: {}, claude: {} })]).then(([questions, sources, todo]) => {
    const held = (i) => [todo.sola[i], todo.claude[i]].find((x) => x && x.as_of); // 新しい版は出たが、確かめている途中のもの
    const q = questions.filter((x) => page.startsWith(new URL(x.url, root).href)).sort((a, b) => b.url.length - a.url.length)[0];
    if (!q) return;
    const ids = [...new Set(q.sources.flatMap((s) => s.source_id || []))], list = ids.map((id) => sources.find((s) => s.id === id)).filter(Boolean);
    if (!list.length) return;
    const checked = list.map((s) => s.checked).filter(Boolean).sort().pop();
    const soon = list.filter((s) => s.who !== 'fixed' && s.next).map((s) => s.next).sort()[0];
    const box = el('section', null, 'itsu'), more = el('details'), wrap = el('div', null, 'scroll'), table = el('table'), head = el('tr'), body = el('tbody');
    box.style.cssText = 'display:flex;flex-direction:column;gap:8px';
    box.append(el('h2', 'いつの数字か'), el('p', '資料ごとに、公表される月に新しい版を確かめ、出た分だけ入れ替えています。' + (checked ? '最後に確かめたのは' + checked.replace(/(\d+)-0?(\d+)-0?(\d+)/, '$1年$2月$3日') : '') + (checked && soon ? '、次は' + (soon <= now ? '今月' : month(soon) + 'ごろ') : '') + (checked ? 'です。' : ''), 'muted'));
    list.filter((s) => held(s.id)).forEach((s) => box.append(el('p', '「' + s.name + '」は新しい版(' + seireki(held(s.id).as_of) + ')が出ています。数字が大きく動いたか、結論に関わるため、内容を確かめています。今は' + seireki(s.as_of) + 'の数字です。', 'muted')));
    ['資料', 'いつの数字', '次に確かめる'].forEach((t) => head.append(el('th', t)));
    list.forEach((s) => {
      const tr = el('tr'), name = el('td'), a = el('a', s.name);
      a.href = new URL(s.page, root).href;
      name.append(a, el('div', s.publisher, 'muted'));
      tr.append(name, el('td', seireki(s.as_of)), el('td', next(s)));
      body.append(tr);
    });
    const thead = el('thead'); thead.append(head); table.append(thead, body); wrap.append(table);
    more.append(el('summary', '資料ごとの時点を見る(' + list.length + '件)'), wrap);
    box.append(more);
    const footer = document.querySelector('main > footer');
    if (footer) footer.before(box); else document.querySelector('main').append(box);
  }).catch((e) => console.error('いつの数字か', e));
})();
