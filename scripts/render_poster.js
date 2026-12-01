// 作图效果「海报式」出图：node scripts/render_poster.js <文章目录>/effects.json outDir [--only F11]
// 只出 effects.json 里 effect = 海报式 的节点；其余节点照旧走默认效果（render.js）。
// 画布和手机上的显示大小取场景模板（templates/<scene>.json 的 poster 画布），字号、检查标准取 catalog/effects.yaml，颜色只来自配色库。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const { visibility, judge, captionClash, outOfCanvas } = require('./poster'), ipmark = require('./ipmark'), { posterCard } = require('./poster_card'), { infoPoster } = require('./poster_info');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const py = (...a) => execFileSync('python3', a).toString();
const opt = (a, k, d) => { const i = a.indexOf(k); return i >= 0 ? a.splice(i, 2)[1] : d; };

async function main() {
  const a = process.argv.slice(2), only = opt(a, '--only', null), [cfgFile, outDir] = a;
  const base = path.dirname(path.resolve(cfgFile)), C = JSON.parse(fs.readFileSync(cfgFile, 'utf8'));
  const E = JSON.parse(py('-c', `import yaml,json,sys;print(json.dumps(yaml.safe_load(open(sys.argv[1]))["effects"]["海报式"],ensure_ascii=False))`, path.join(ROOT, 'catalog', 'effects.yaml')));
  const T = JSON.parse(fs.readFileSync(path.join(ROOT, 'templates', C.scene + '.json'), 'utf8')), CV = T.canvas[E.canvas];
  if (!CV) throw new Error(`场景 ${C.scene} 没有 ${E.canvas} 画布，先在 templates/${C.scene}.json 里加`);
  const sizes = py(path.join(HERE, 'scene.py'), C.scene, E.canvas, '--effect', '海报式'), minPx = +sizes.match(/--min-px:(\d+)px/)[1];
  const css = f => fs.readFileSync(path.join(ROOT, 'styles', f), 'utf8'), errs = [];
  const res = JSON.parse(py(path.join(HERE, 'palette.py'), 'resolve', JSON.stringify(C.palette || C.theme), C.scene)), theme = res.name; errs.push(...res.errs);
  const plan = require('child_process').spawnSync('python3', [path.join(HERE, 'effects.py'), 'plan', cfgFile], { encoding: 'utf8' }).stdout.split('\n').filter(l => l.startsWith('✗'));   // 有 ✗ 时 effects.py 退出码非 0，照样读它的输出
  errs.push(...plan.map(l => l.slice(2)));
  // 哪些节点出海报式：effects.json 里写了 effect = 海报式 的；顶层 default = 海报式 时，配图规格里其余节点也都出（信息版）
  const specFile = path.join(base, C.specs || 'figure-specs.json'), SPECS = fs.existsSync(specFile) ? JSON.parse(fs.readFileSync(specFile, 'utf8')) : {};
  const all = { ...(C.default === '海报式' ? Object.fromEntries(Object.keys(SPECS).map(k => [k, { effect: '海报式' }])) : {}), ...C.nodes };
  const nodes = Object.entries(all).filter(([k, o]) => o.effect === '海报式' && (!only || k === only)).sort(([a], [b]) => a.localeCompare(b, 'en', { numeric: true }));
  const used = Object.values(all).filter(o => o.poster).map(o => o.poster.glyphs?.[0]?.ch).filter(Boolean);
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch();
  for (const [fid, o] of nodes) {
    const colors = py(path.join(HERE, 'tokens_css.py'), theme, T.surface === 'ink' ? 'paper' : T.surface);
    if (!o.poster) { await info(b, fid, o, { T, CV, sizes, css, theme, colors, base, used, errs, outDir }); continue; }
    const page = { id: fid, kicker: o.poster.kicker, data: o.poster };
    const html = `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css('cover.css')}${css('xiaolvshu.css')}${css('ipmark.css')}</style></head><body class="c-poster x-cover x-pcard">${posterCard(page, 0, 0, ipmark.html(T.ip_mark, CV.w, ipmark.toneOf(ROOT, theme), /^F\d+$/.test(fid) ? +fid.slice(1) : 0), base)}</body></html>`;
    const p = await b.newPage({ viewport: { width: CV.w, height: CV.h }, deviceScaleFactor: T.dpr });
    await p.setContent(html); await p.evaluate(() => document.fonts.ready);
    const qa = await p.evaluate(({ minPx, exempt }) => {
      const texty = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      const all = [...document.querySelectorAll('body *')], skip = e => exempt.some(x => e.closest(x));
      return { small: all.filter(e => !skip(e) && texty(e) && parseFloat(getComputedStyle(e).fontSize) < minPx - .5).map(e => e.textContent.trim().slice(0, 12)), focus: document.querySelectorAll('.focus').length };
    }, { minPx, exempt: E.min_exempt });
    if (qa.small.length) errs.push(`${fid} 字太小（手机上 < ${T.min_pt}pt）：${qa.small.join(' / ')}`);
    if (qa.focus !== 1) errs.push(`${fid} 强调色应只有 1 处，现在 ${qa.focus} 处`);
    const vis = await visibility(p); errs.push(...judge(vis, E.check, fid, false), ...await captionClash(p, fid, .12), ...await outOfCanvas(p, fid), ...await ipmark.check(p, T.ip_mark, fid));
    const f = path.join(outDir, o.out || fid + '.png'); await p.screenshot({ path: f }); await p.close(); ipmark.stamp(f, T.ip_mark, { Title: (o.poster.caption?.title || '').replace(/\n/g, '') });
    console.log(`${fid} 海报式 · ${theme} → ${f}  (${CV.w * T.dpr}×${CV.h * T.dpr})，大字露出 ${vis.glyphs.map(r => Math.round(r * 100) + '%').join(' / ')}，主体露出 ${Math.round(vis.subject * 100)}%`);
  }
  await b.close();
  errs.forEach(e => console.log('✗ ' + e));
  console.log(errs.length ? `海报式自检 ${errs.length} 项不过` : '海报式自检通过');
  if (errs.length) process.exitCode = 1;
}
// 海报式 · 信息版：没有 poster 块的节点，按配图规格的 type 出（scripts/poster_info.js）。大字、眉题没写就自动挑（auto_poster.py info）
async function info(b, fid, o, X) {
  const spec = X.SPECS_ || JSON.parse(fs.readFileSync(path.join(X.base, 'figure-specs.json'), 'utf8'))[fid];
  if (!spec) { X.errs.push(`${fid} 选了海报式，但没有海报版面，也没有配图规格（figure-specs.json）`); return; }
  const pick = o.glyph !== undefined && o.kicker !== undefined ? {} : JSON.parse(py(path.join(HERE, 'auto_poster.py'), 'info', X.base, fid, ...X.used));
  const glyph = o.glyph ?? pick.glyph, kicker = o.kicker ?? pick.kicker; if (glyph) X.used.push(glyph);
  const rules = py(path.join(HERE, 'rules.py')), extra = py(path.join(HERE, 'tokens_css.py'), X.theme, 'paper').replace(':root', '.p-phone .scr');
  const html = `<html><head><meta charset="utf-8"><style>${X.colors}${extra}${rules}${X.sizes.replace(/--fs-(lead|body)[^;]*;/g, '')}${X.css('post.css')}${X.css('post-print.css')}${X.css('ipmark.css')}${X.css('poster_info.css')}</style></head>
    <body class="paper print x-pinfo">${infoPoster(spec, { glyph, kicker, ip: ipmark.html(X.T.ip_mark, X.CV.w, ipmark.toneOf(ROOT, X.theme), /^F\d+$/.test(fid) ? +fid.slice(1) : 0) })}</body></html>`;
  const p = await b.newPage({ viewport: { width: X.CV.w, height: X.CV.h }, deviceScaleFactor: X.T.dpr });
  await p.setContent(html); await p.evaluate(() => document.fonts.ready);
  // 一张图只给一处强调色：图里已经有焦点（.focus）时，结论里的 [ ] 改成加粗下划线，不再上强调色
  await p.evaluate(() => { if (document.querySelector('.focus')) document.querySelectorAll('.p-answer .p-hot').forEach(e => { e.className = 'x-em'; }); });
  const minPx = +rules.match(/--min-px:(\d+)px/)[1];
  const qa = await p.evaluate(minPx => {
    const texty = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    const small = [...document.querySelectorAll('body *')].filter(e => !e.closest('.p-phone, .x-pmeta, .ip-ghost') && texty(e) && parseFloat(getComputedStyle(e).fontSize) < minPx - .5).map(e => e.textContent.trim().slice(0, 12));
    // 大字不能压到标题、副题的字（大字字形比字框略小）
    const g = document.querySelector('.x-big'), hits = [];
    if (g) { const r = g.getBoundingClientRect(), f = parseFloat(getComputedStyle(g).fontSize), G = { l: r.left + f * .06, r: r.right - f * .06, t: r.top + f * .1, b: r.bottom - f * .1 };
      for (const el of document.querySelectorAll('.p-title, .p-sub, .p-fig, .x-pmeta')) { const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        while (w.nextNode()) { const rg = document.createRange(); rg.selectNodeContents(w.currentNode); for (const q of rg.getClientRects()) if (q.width && !(q.right <= G.l || q.left >= G.r || q.bottom <= G.t || q.top >= G.b)) hits.push(w.currentNode.textContent.trim().slice(0, 8)); } } }
    return { small, focus: document.querySelectorAll('.focus, .p-hot').length, hits: [...new Set(hits)], h: Math.ceil(document.body.getBoundingClientRect().height) };
  }, minPx);
  if (qa.small.length) X.errs.push(`${fid} 字太小（手机上 < ${X.T.min_pt}pt）：${qa.small.join(' / ')}`);
  if (qa.focus > 1) X.errs.push(`${fid} 强调色应只有 1 处，现在 ${qa.focus} 处`);
  if (qa.hits.length) X.errs.push(`${fid} 大字「${glyph}」压在字上：${qa.hits.join(' / ')}`);
  X.errs.push(...await ipmark.check(p, X.T.ip_mark, fid));
  const f = path.join(X.outDir, o.out || fid + '.png'); await p.setViewportSize({ width: X.CV.w, height: qa.h }); await p.screenshot({ path: f }); await p.close();
  ipmark.stamp(f, X.T.ip_mark, { Title: String(spec.data.title || '').replace(/\[|\]|\n/g, '') });
  console.log(`${fid} 海报式·信息版（${spec.type}）· ${X.theme} → ${f}  (${X.CV.w * X.T.dpr}×${qa.h * X.T.dpr})，大字「${glyph || '无'}」`);
}
main();
