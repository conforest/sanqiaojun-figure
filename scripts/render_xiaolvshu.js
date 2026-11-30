// 小绿书（公众号图片消息）：node scripts/render_xiaolvshu.js xiaolvshu-need.json outDir [--theme orange]
// 场景模板 templates/xiaolvshu.json 定画布、显示大小、字号和版式；颜色只来自 themes/*.json；图的版式和推文配图共用 scripts/layouts.js。
// 输入是小绿书需求单（一张卡一个判断，图从配图链取，文案从认知链压缩）。产出：X1.png…（3:4 卡片）、xiaolvshu.json（标题、正文、图片顺序）、preview.png（手机上滑着看的样子）。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const { L, esc, hot } = require('./layouts'), { visibility, judge } = require('./poster');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const opt = (a, k, d) => { const i = a.indexOf(k); return i >= 0 ? a.splice(i, 2)[1] : d; };
const norm = s => String(s).replace(/[\s“”"「」『』·]/g, '');
const py = (...a) => execFileSync('python3', a).toString();
const grain = `<svg class="grain" width="100%" height="100%"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2"/><feColorMatrix type="saturate" values="0"/></filter><rect width="100%" height="100%" filter="url(#n)" opacity=".25"/></svg>`;

// 需求自检：张数、首图、每个认知节点都落在卡上、配图节点存在、文案字数和叫法
function checkNeed(N, T, base) {
  const e = [], P = N.pages, rd = f => JSON.parse(fs.readFileSync(path.join(base, f), 'utf8'));
  if (P.length < T.pages.min || P.length > T.pages.max) e.push(`卡片 ${P.length} 张，应 ${T.pages.min} 到 ${T.pages.max} 张`);
  if (P[0]?.role !== 'cover') e.push('第一张要是首图（role: cover）');
  const chain = rd(N.source.chain), fc = rd(N.source.figure_chain), fids = new Set(fc.nodes.map(n => n.fid));
  const covered = new Set(P.flatMap(p => p.covers || []));
  for (const n of chain.nodes) if (!covered.has(n.id)) e.push(`认知节点 ${n.id}「${n.new_step}」没有落在任何一张卡上`);
  for (const p of P) {
    for (const c of p.covers || []) if (!chain.nodes.some(n => n.id === c)) e.push(`${p.id} covers 里的 ${c} 不在认知链里`);
    if (p.fid && !fids.has(p.fid)) e.push(`${p.id} 的配图节点 ${p.fid} 不在配图链里`);
    if (p.role !== 'cover' && !p.fid) e.push(`${p.id} 没写取自哪个配图节点（fid）`);
  }
  const C = N.copy, len = s => [...String(s).replace(/\s/g, '')].length;
  if (len(C.title) > T.copy.title_max) e.push(`标题 ${len(C.title)} 字，超过 ${T.copy.title_max}`);
  if (len(C.text) > T.copy.text_max) e.push(`正文 ${len(C.text)} 字，超过 ${T.copy.text_max}`);
  const warn = len(C.text) < T.copy.text_aim[0] || len(C.text) > T.copy.text_aim[1] ? [`正文 ${len(C.text)} 字，建议 ${T.copy.text_aim.join(' 到 ')} 字`] : [];
  if (N.source.text) {
    const art = norm(fs.readFileSync(path.join(base, N.source.text), 'utf8'));
    for (const t of C.terms || []) { if (!art.includes(norm(t))) e.push(`文案用词「${t}」正文里没有，叫法要和正文一致`); if (!norm(C.text).includes(norm(t))) e.push(`terms 里的「${t}」文案里没用到`); }
  }
  return { errs: e, warn };
}

// 首图：图文穿插海报。两个字上下错开（左上、右下），主体从顶上吊下来，夹在两字之间；焦点字压回主体前面
function cover(page, T, base) {
  const P = page.form.styles.poster, G = T.layout.poster, chars = [...P.display], u = v => `calc(var(--u) * ${v})`;
  const at = i => i === 0 ? `left:${u(G.first.left)};top:${u(G.first.top)}` : `right:${u(G.last.right)};top:${u(G.last.top)}`;
  const glyphs = cls => `<div class="gl ${cls}" style="font-size:${u(G.glyph_u)}">${chars.map((ch, i) => `<span class="${ch === P.front ? 'hot' + (cls === 'front' ? ' focus' : '') : ''}" style="${at(i)}">${esc(ch)}</span>`).join('')}</div>`;
  // 主体：按灯罩下沿定位；主体顶不在画布顶时，把 SVG 的吊线往上接长（改 viewBox，不另画线）
  const S = G.subject, svg = fs.readFileSync(path.join(base, P.subject.image), 'utf8'), [, , vw, vh] = svg.match(/viewBox="([\d.\s-]+)"/)[1].split(/\s+/).map(Number);
  const unit = S.height / vh, top = S.rim - S.rim_at * S.height, ext = Math.max(0, top / unit);
  const longer = ext ? svg.replace(/viewBox="[^"]+"/, `viewBox="0 ${-ext} ${vw} ${vh + ext}"`).replace(/(<rect[^>]*?)y="0"([^>]*?)height="(\d+)"/, (m, a, b, h) => `${a}y="${-ext}"${b}height="${+h + ext}"`) : svg;
  const src = 'data:image/svg+xml;base64,' + Buffer.from(longer).toString('base64');
  const subj = `<img class="subj" src="${src}" style="left:${S.cx_pct}%;top:${u(top - ext * unit)};height:${u(S.height + ext * unit)}">`;
  const cy = S.rim - G.ring.d * .3;
  const deco = `<i class="ring" style="left:calc(${S.cx_pct}% - ${u(G.ring.d / 2)});top:${u(cy - G.ring.d / 2)};width:${u(G.ring.d)};height:${u(G.ring.d)}"></i>`
    + `<i class="dot" style="right:${u(6)};top:${u(G.first.top + 2)}"></i>`
    + `<div class="rules" style="right:0;top:${u(G.first.top + 8)}">${`<i style="width:${u(9)}"></i>`.repeat(3)}</div>`;
  const parts = P.subline.split(/[，,]/), sub = `<div class="x-sub" style="left:${u(G.subline.left)};bottom:${u(G.subline.bottom)}">${parts.map((s, i) => esc(s) + (i < parts.length - 1 ? '<b>·</b>' : '')).join('<br>')}</div>`;
  return `<div class="c-wrap">${deco}${glyphs('back')}${subj}${glyphs('front')}${sub}${grain}</div>`;
}

// 内页卡：标题 / 图 / 结论 / 署名。图来自配图链节点：spec 指向 figure-specs.json，或直接写 type + data
function card(page, specs) {
  const s = page.spec ? specs[page.spec] : page, d = s.data;
  const fig = L[s.type](Object.assign({}, d), s.look);
  return `<div class="p-title">${hot(d.title)}</div>${d.sub ? `<div class="p-sub">${esc(d.sub)}</div>` : ''}<div class="x-fig"><div class="x-fit">${fig}</div></div>${d.answer ? `<div class="p-answer">${hot(d.answer)}</div>` : ''}<div class="p-sign"><b>三桥君</b><span>${esc(d.sign || 'AI 落地记录')}</span></div>`;
}

// 图按 zoom 缩放：字跟着变，宽度按缩放后重新排（宽写成 px，zoom 会把它乘回卡片宽）。返回这个缩放下图高不超过剩余高度的最大值
const fitZoom = (p, lo, hi) => p.evaluate(({ lo, hi }) => {
  const box = document.querySelector('.x-fig').getBoundingClientRect(), f = document.querySelector('.x-fit');
  const fits = z => { f.style.zoom = z; f.style.width = `${box.width / z}px`; return f.getBoundingClientRect().height <= box.height + 1; };
  for (let z = hi; z > lo - .2; z -= .02) if (fits(+z.toFixed(2))) return +z.toFixed(2);
  return lo - .2;
}, { lo, hi });
const zoomTo = (p, z) => p.evaluate(z => { const box = document.querySelector('.x-fig').getBoundingClientRect(), f = document.querySelector('.x-fit'); f.style.zoom = z; f.style.width = `${box.width / z}px`; return z; }, z);

async function main() {
  const a = process.argv.slice(2), theme = opt(a, '--theme', 'orange');
  const [needFile, outDir] = a, base = path.dirname(path.resolve(needFile)), N = JSON.parse(fs.readFileSync(needFile, 'utf8'));
  const T = JSON.parse(fs.readFileSync(path.join(ROOT, 'templates', 'xiaolvshu.json'), 'utf8')), C = T.canvas.card;
  const specs = N.source.figure_specs ? JSON.parse(fs.readFileSync(path.join(base, N.source.figure_specs), 'utf8')) : {};
  const { errs, warn } = checkNeed(N, T, base);
  const sizes = py(path.join(HERE, 'scene.py'), 'xiaolvshu', 'card'), minPx = +sizes.match(/--min-px:(\d+)px/)[1];
  const colors = py(path.join(HERE, 'tokens_css.py'), theme, T.surface);
  const css = f => fs.readFileSync(path.join(ROOT, 'styles', f), 'utf8');
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(), files = [];
  const htmlOf = pg => pg.role === 'cover'
    ? `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css('cover.css')}${css('xiaolvshu.css')}</style></head><body class="c-poster x-cover">${cover(pg, T, base)}</body></html>`
    : `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css('post.css')}${css('xiaolvshu.css')}</style></head><body class="${T.surface} x-card">${card(pg, specs)}</body></html>`;
  // 第一遍：每张卡的图最多能放多大。一组卡用同一个缩放（取最小的那张），字号整组一致
  const fit = {};
  for (const pg of N.pages.filter(x => x.role !== 'cover')) {
    const p = await b.newPage({ viewport: { width: C.w, height: C.h } });
    await p.setContent(htmlOf(pg)); await p.evaluate(() => document.fonts.ready);
    fit[pg.id] = await fitZoom(p, T.fit.scale_min, T.fit.scale_max); await p.close();
  }
  const zoom = Math.max(T.fit.scale_min, Math.min(...Object.values(fit)));
  for (const [id, z] of Object.entries(fit)) if (z < T.fit.scale_min) errs.push(`${id} 图太高，缩到 ${T.fit.scale_min * 100}% 也放不下：拆成两张卡或删内容`);
  console.log(`整组图的缩放 ${Math.round(zoom * 100)}%（由 ${Object.keys(fit).find(k => fit[k] === Math.min(...Object.values(fit)))} 决定；各张最多能到 ${Object.entries(fit).map(([k, z]) => `${k} ${Math.round(z * 100)}%`).join('、')}）`);
  for (const pg of N.pages) {
    const p = await b.newPage({ viewport: { width: C.w, height: C.h }, deviceScaleFactor: T.dpr }), isCover = pg.role === 'cover';
    const html = htmlOf(pg);
    await p.setContent(html); await p.evaluate(() => document.fonts.ready);
    const scale = isCover ? 1 : await zoomTo(p, zoom);
    const qa = await p.evaluate(({ minPx, zoomK }) => {
      const W = innerWidth, H = innerHeight, all = [...document.querySelectorAll('body *')].filter(e => !e.closest('.p-sign') && !e.closest('.p-phone') && !e.closest('.grain'));
      const small = all.filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) * (e.closest('.x-fit') ? zoomK : 1) < minPx - .5).map(e => e.textContent.trim().slice(0, 12));
      const cov = document.body.classList.contains('c-poster');
      const out = cov ? [] : all.filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1); }).map(e => e.className || e.textContent.trim().slice(0, 8));
      return { small, out, focus: document.querySelectorAll('.focus').length, hotAnswer: !!document.querySelector('.p-answer .p-hot') };
    }, { minPx, zoomK: scale });   // 计算出的字号不含 zoom，要乘回去
    if (qa.small.length) errs.push(`${pg.id} 字太小（手机上 < ${T.min_pt}pt）：${qa.small.join(' / ')}`);
    if (qa.out.length) errs.push(`${pg.id} 有东西出了卡片：${[...new Set(qa.out)].join(' ')}`);
    if (qa.focus > 1 || (qa.focus === 0 && !qa.hotAnswer)) errs.push(`${pg.id} 焦点应只有 1 个，现在 ${qa.focus} 个`);   // 图里没有焦点时，结论句里的橙字就是焦点
    if (isCover) {
      const vis = await visibility(p); errs.push(...judge(vis, T.poster_check, pg.id, true));
      console.log(`  穿插：大字露出 ${vis.glyphs.map(r => Math.round(r * 100) + '%').join(' / ')}，主体露出 ${Math.round(vis.subject * 100)}%`);
      // 缩略图检查：首图在信息流里约 thumb.view_pt 宽，副题要还能读
      const k = T.canvas.thumb.view_pt / C.w, fs_ = await p.evaluate(() => parseFloat(getComputedStyle(document.querySelector('.x-sub')).fontSize));
      if (fs_ * k < T.thumb_min_pt) errs.push(`${pg.id} 缩略图里副题只有 ${(fs_ * k).toFixed(1)}pt，至少 ${T.thumb_min_pt}pt`);
    }
    const f = path.join(outDir, pg.id + '.png'); await p.screenshot({ path: f }); await p.close(); files.push(f);
    console.log(`${pg.id} → ${f}  (${C.w * T.dpr}×${C.h * T.dpr})`);
  }
  fs.writeFileSync(path.join(outDir, 'xiaolvshu.json'), JSON.stringify({ template: T.version, theme, zoom, title: N.copy.title, text: N.copy.text, images: files.map(f => path.basename(f)) }, null, 1));
  // 预览：左边是首图在信息流里的样子，右边是滑着看的全部卡片（按手机上的真实大小缩放）
  const img = f => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64');
  const paper = py(path.join(HERE, 'tokens_css.py'), theme, 'paper'), cw = 188, ch = cw * C.h / C.w;
  const P = await b.newPage({ viewport: { width: 1400, height: 800 }, deviceScaleFactor: 2 });
  await P.setContent(`<html><head><meta charset="utf-8"><style>${paper}*{box-sizing:border-box;margin:0}body{background:var(--m-chipbg);font-family:var(--font-zh);color:var(--m-text);padding:24px;display:flex;gap:36px;align-items:flex-start;width:1400px}
    .cap{font-size:13px;color:var(--m-sub);margin:0 0 8px}.feed{width:${T.canvas.thumb.view_pt}px;background:var(--m-fill);border-radius:10px;overflow:hidden;box-shadow:var(--m-shadow)}.feed img{width:100%;display:block}.feed .t{font-size:14px;font-weight:700;padding:8px 10px 10px;line-height:1.4}
    .grid{display:grid;grid-template-columns:repeat(5,${cw}px);gap:14px}.grid div{position:relative}.grid img{width:${cw}px;height:${ch}px;display:block;border-radius:6px;box-shadow:var(--m-shadow)}.grid b{position:absolute;left:6px;top:6px;font-size:11px;background:var(--m-text);color:var(--page);border-radius:8px;padding:1px 7px}</style></head>
    <body><div><div class="cap">首图在信息流里（约 ${T.canvas.thumb.view_pt}pt 宽）</div><div class="feed"><img src="${img(files[0])}"><div class="t">${esc(N.copy.title)}</div></div></div>
    <div><div class="cap">滑着看的 ${files.length} 张（每张 ${C.w}×${C.h}）</div><div class="grid">${files.map((f, i) => `<div><img src="${img(f)}"><b>${i + 1}</b></div>`).join('')}</div></div></body></html>`);
  const h = await P.evaluate(() => Math.ceil(document.body.scrollHeight)) ;
  await P.screenshot({ path: path.join(outDir, 'preview.png'), clip: { x: 0, y: 0, width: 1400, height: h } });
  await b.close();
  warn.forEach(w => console.log('! ' + w));
  errs.forEach(e => console.log('✗ ' + e));
  console.log(errs.length ? `小绿书自检 ${errs.length} 项不过` : '小绿书自检通过');
  if (errs.length) process.exitCode = 1;
}
main();
