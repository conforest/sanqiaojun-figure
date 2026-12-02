// 图文穿插的共用部分（封面 D、小绿书首图）：穿插检查。约定的类名：.c-poster .c-wrap 里，.gl.back span 是主体后面的大字，.gl.front span.hot 是压回主体前面的字，.subj 是主体
const { execFileSync } = require('child_process');
// 穿插检查（2026-11-30）：字和主体都要认得出。把要量的东西涂黑、挡它的东西涂白，数黑像素，算露出比例
const darkCount = buf => +execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), ['-c', 'import sys,io;from PIL import Image;im=Image.open(io.BytesIO(sys.stdin.buffer.read())).convert("L");print(sum(im.histogram()[:60]))'], { input: buf }).toString();
async function visibility(p) {
  // 量图专用的临时样式（黑 = 要量的东西，白 = 挡它的东西），只在这里用，不进成图
  const shot = async css => { await p.evaluate(c => { const t = document.createElement('style'); t.dataset.vis = 1; t.textContent = c; document.head.appendChild(t); }, css); const b = await p.screenshot(); await p.evaluate(() => document.querySelectorAll('style[data-vis]').forEach(e => e.remove())); return darkCount(b); };
  const base = 'body{background:#fff!important}.c-poster .c-wrap *{visibility:hidden!important}';
  const show = (sel, color) => `.c-poster .c-wrap ${sel}{visibility:visible!important;${color === 'subj-black' ? 'filter:brightness(0)!important' : color === 'subj-white' ? 'filter:brightness(0) invert(1)!important' : `color:${color}!important`}}`;
  const n = await p.evaluate(() => document.querySelectorAll('.gl.back span').length);
  const front = await p.evaluate(() => [...document.querySelectorAll('.gl.front span')].map(e => e.classList.contains('hot') && !e.classList.contains('off')));
  const out = { glyphs: [], subject: 1 };
  for (let i = 1; i <= n; i++) {
    const me = show(`.gl.back span:nth-child(${i})`, '#000');
    const alone = await shot(base + me);
    const cover = show('.subj', 'subj-white') + (front[i - 1] ? show(`.gl.front span:nth-child(${i})`, '#000') : '');
    out.glyphs.push(alone ? (await shot(base + me + cover)) / alone : 1);
  }
  const subj = show('.subj', 'subj-black'), fronts = front.map((f, k) => f ? show(`.gl.front span:nth-child(${k + 1})`, '#fff') : '').join('');
  const a = await shot(base + subj);
  out.subject = a ? (await shot(base + subj + fronts)) / a : 1;
  return out;
}

// 按模板的 poster_check 判：每个字露出 ≥ glyph_min、主体露出 ≥ subject_min；two_way 时要两向穿插
function judge(vis, R, label, twoWay) {
  const errs = [];
  vis.glyphs.forEach((r, i) => { if (r < R.glyph_min) errs.push(`${label} 第 ${i + 1} 个大字只露出 ${Math.round(r * 100)}%，至少 ${R.glyph_min * 100}%`); });
  const behind = vis.glyphs.some(r => r < R.touch), before = vis.subject < R.touch;
  if (twoWay && !(behind && before)) errs.push(`${label} 穿插要两向：${behind ? '' : '主体没有挡住任何字；'}${before ? '' : '没有字压在主体前面'}`);
  if (vis.subject < R.subject_min) errs.push(`${label} 主体只露出 ${Math.round(vis.subject * 100)}%，至少 ${R.subject_min * 100}%`);
  return errs;
}
// 说明压字检查（海报式）：底部说明（.x-cap）不能压在大字、标签上（主体图带阴影留白，不查），否则读不清
// subjInset：主体框四边各缩这个比例再查（去掉阴影留白），不传就不查主体；海报式配图节点传 .12
async function captionClash(p, label, subjInset) {
  const hits = await p.evaluate(subjInset => {
    const cap = document.querySelector('.x-cap'); if (!cap) return [];
    const c = cap.getBoundingClientRect(), hit = r => r.width && !(r.right <= c.left || r.left >= c.right || r.bottom <= c.top || r.top >= c.bottom);
    const glyphBox = e => { const g = document.createRange(); g.selectNodeContents(e); const r = g.getBoundingClientRect(), fs = parseFloat(getComputedStyle(e).fontSize); return new DOMRect(r.left, r.top + fs * .08, r.width, r.height - fs * .2); };   // 字形比字框略矮
    return [...[...document.querySelectorAll('.gl.back span')].filter(e => hit(glyphBox(e))).map(e => '大字「' + e.textContent + '」'),
      ...[...document.querySelectorAll('.x-tag')].filter(e => hit(e.getBoundingClientRect())).map(e => e.classList.contains('subj') ? '主体' : '标签「' + e.textContent + '」'),
      ...(subjInset ? [...document.querySelectorAll('.rules')].filter(e => { const r = e.getBoundingClientRect(), w = document.createTreeWalker(cap, NodeFilter.SHOW_TEXT), lines = [];   // 细线只和说明真正的字行比，不和说明框比
        while (w.nextNode()) { const g = document.createRange(); g.selectNodeContents(w.currentNode); lines.push(...g.getClientRects()); }
        return lines.some(l => l.width && !(r.right <= l.left || r.left >= l.right || r.bottom <= l.top || r.top >= l.bottom)); }).map(() => '细线') : []),
      ...(subjInset ? [...document.querySelectorAll('.subj, .x-block')].filter(e => { const r = e.getBoundingClientRect(), dx = r.width * subjInset, dy = r.height * subjInset; return hit(new DOMRect(r.left + dx, r.top + dy, r.width - 2 * dx, r.height - 2 * dy)); }).map(() => '主体') : [])];
  }, subjInset);
  return hits.map(h => `${label} 底部说明压在${h}上`);
}
// 出界检查：标签、说明、主体不能跑出画布（大字可以故意出血）
async function outOfCanvas(p, label) {
  const bad = await p.evaluate(() => { const W = innerWidth, H = innerHeight;
    return [...document.querySelectorAll('.x-tag, .x-cap, .subj, .x-block')].filter(e => { const r = e.getBoundingClientRect(); return r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1; }).map(e => e.classList.contains('subj') || e.classList.contains('x-block') ? '主体' : e.classList.contains('x-cap') ? '底部说明' : '标签「' + e.textContent + '」'); });
  return bad.map(b => `${label} ${b}跑出画布`);
}
// 量主角（2026-12-01）：主角外框（大字按字形、实物、HTML 主角、标签）、底部说明顶边、整词大字出没出界、单字出血多少。单位 px
async function measureHero(p) {
  return p.evaluate(() => {
    const W = innerWidth, box = [], words = [], bleed = [];
    const txt = e => { const g = document.createRange(); g.selectNodeContents(e); const r = g.getBoundingClientRect(), fs = parseFloat(getComputedStyle(e).fontSize); return { l: r.left, r: r.right, t: r.top + fs * .08, b: r.bottom - fs * .12 }; };
    for (const e of document.querySelectorAll('.gl.back span')) { const r = txt(e); box.push(r);
      if (e.classList.contains('whole')) { const fs = parseFloat(getComputedStyle(e).fontSize), safe = innerHeight / 100 * 2;   // 整词离边至少 2u；字距收紧时字形会超出字框，再按字号留 6%
        words.push({ ch: e.textContent, over: Math.max(0, safe - r.l, r.r + fs * .06 - (W - safe)), w: r.r - r.l }); }
      else bleed.push({ ch: e.textContent, out: (Math.max(0, -r.l) + Math.max(0, r.r - W)) / (r.r - r.l) }); }
    for (const e of document.querySelectorAll('.subj, .x-block, .x-tag')) { const r = e.getBoundingClientRect(); box.push({ l: r.left, r: r.right, t: r.top, b: r.bottom }); }
    const cap = document.querySelector('.x-cap')?.getBoundingClientRect();
    return { bottom: Math.max(...box.map(r => r.b)), top: Math.min(...box.map(r => r.t)), capTop: cap ? cap.top : innerHeight, words, bleed, u: innerHeight / 100 };
  });
}
// 设计底线（2026-12-01）：不管内容齐不齐，版面都不能有这些缺陷
async function designCheck(p, label, R = { void_max: 8, bleed_max: .35 }) {
  const m = await measureHero(p), e = [], gap = (m.capTop - m.bottom) / m.u;
  if (gap > R.void_max) e.push(`${label} 主角和底部说明之间空了 ${gap.toFixed(0)}u（最多 ${R.void_max}u），主角没撑满`);
  m.words.filter(w => w.over > 1).forEach(w => e.push(`${label} 大字「${w.ch}」是整词，不能出血，现在出界 ${Math.round(w.over)}px`));
  m.bleed.filter(b => b.out > R.bleed_max).forEach(b => e.push(`${label} 大字「${b.ch}」出血 ${Math.round(b.out * 100)}%（最多 ${R.bleed_max * 100}%），认不出`));
  const deco = await p.evaluate(() => { const hits = [], T = [];
    for (const e of document.querySelectorAll('.gl.back span, .x-tag, .x-cap')) { const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), fs = parseFloat(getComputedStyle(e).fontSize), big = e.matches('.gl span'); while (w.nextNode()) { const g = document.createRange(); g.selectNodeContents(w.currentNode); T.push(...[...g.getClientRects()].map(q => big ? new DOMRect(q.left, q.top + fs * .1, q.width, q.height - fs * .25) : q)); } }   // 大字按字形算（字框比字形高）
    for (const d of document.querySelectorAll('.rules, .ring')) { const r = d.getBoundingClientRect(); if (T.some(q => q.width && !(r.right <= q.left || r.left >= q.right || r.bottom <= q.top || r.top >= q.bottom))) hits.push(d.className); }
    return hits; });
  deco.forEach(d => e.push(`${label} 装饰（${d}）压到了字`));
  return e;
}
module.exports = { visibility, judge, captionClash, outOfCanvas, measureHero, designCheck };
