// 作图效果「海报式」出图：node scripts/render_poster.js <文章目录>/effects.json outDir [--only F11]
// 只出 effects.json 里 effect = 海报式 的节点；其余节点照旧走默认效果（render.js）。
// 画布和手机上的显示大小取场景模板（templates/<scene>.json 的 poster 画布），字号、检查标准取 catalog/effects.yaml，颜色只来自配色库。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const { visibility, judge, captionClash, outOfCanvas, measureHero, designCheck } = require('./poster'), ipmark = require('./ipmark'), { posterCard } = require('./poster_card'), { compose } = require('./poster_compose');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const py = (...a) => execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), a).toString();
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
  const plan = require('child_process').spawnSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), [path.join(HERE, 'effects.py'), 'plan', cfgFile], { encoding: 'utf8' }).stdout.split('\n').filter(l => l.startsWith('✗'));   // 有 ✗ 时 effects.py 退出码非 0，照样读它的输出
  errs.push(...plan.map(l => l.slice(2)));
  // 哪些节点出海报式：effects.json 里写了 effect = 海报式 的；顶层 default = 海报式 时，配图规格里其余节点也都出（信息版）
  const specFile = path.join(base, C.specs || 'figure-specs.json'), SPECS = fs.existsSync(specFile) ? JSON.parse(fs.readFileSync(specFile, 'utf8')) : {};
  const all = { ...(C.default === '海报式' ? Object.fromEntries(Object.keys(SPECS).map(k => [k, { effect: '海报式' }])) : {}), ...C.nodes };
  const nodes = Object.entries(all).filter(([k, o]) => o.effect === '海报式' && (!only || k === only)).sort(([a], [b]) => a.localeCompare(b, 'en', { numeric: true }));
  const used = Object.values(all).filter(o => o.poster).map(o => o.poster.glyphs?.[0]?.ch).filter(Boolean);
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch();
  for (let [fid, o] of nodes) {
    const colors = py(path.join(HERE, 'tokens_css.py'), theme, T.surface === 'ink' ? 'paper' : T.surface);
    const htmlOf = P => `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css('cover.css')}${css('xiaolvshu.css')}${css('ipmark.css')}${P.blocks?.length ? css('post.css').replace(/body\{[^}]*\}/, '').replace(/^\*\{[^}]*\}/m, '') : ''}${css('poster_brief.css')}</style></head><body class="c-poster x-cover x-pcard">${posterCard({ id: fid, kicker: P.kicker, data: P }, 0, 0, ipmark.html(T.ip_mark, CV.w, ipmark.toneOf(ROOT, theme), /^F\d+$/.test(fid) ? +fid.slice(1) : 0), base)}</body></html>`;
    const p = await b.newPage({ viewport: { width: CV.w, height: CV.h }, deviceScaleFactor: T.dpr });
    const show = async P => { await p.setContent(htmlOf(P)); await p.evaluate(() => document.fonts.ready); };
    // 没写 poster 块：按配图需求的 brief 排（scripts/poster_compose.js）。按需取用：字段齐就照用，缺了、超了按固定规则补位（scripts/brief.py fill），不打回
    // 先量再排：先量底部说明的顶边，得到主角区；再按量到的主角外框调缩放 k，直到撑满主角区、整词不出界（最多 6 次）
    if (!o.poster) {
      const r = JSON.parse(py(path.join(HERE, 'brief.py'), 'fill', base, fid, '--json')), spec = SPECS[fid];
      if (r.notes.length) console.log(`· ${fid} 补位：${r.notes.join('；')}`);
      let P = compose(r.brief, spec); await show(P);
      const m0 = await measureHero(p), capTop = m0.capTop / m0.u, Tz = r.brief.kicker ? 9 : 6, zone = { T: Tz, H: capTop - 3 - Tz, capTop };
      let k = 1;
      for (let i = 0; i < 6; i++) {
        P = compose(r.brief, spec, zone, k); await show(P);
        const m = await measureHero(p), want = (capTop - 3) * m.u, span = m.bottom - zone.T * m.u;
        const kv = span > 0 ? (want - zone.T * m.u) / span : 1;
        const kw = Math.min(1, ...m.words.map(w => w.over > 1 ? (w.w - w.over - m.u) / w.w : 1), ...m.bleed.map(x => x.out > .3 ? .92 : 1));
        const k2 = k * Math.min(kv, kw);
        if (Math.abs(k2 - k) / k < .015) break;
        k = Math.max(.4, Math.min(1.6, k2));
      }
      // 主角被宽度卡住、高度撑不满时：整组往下落，贴着底部说明，空白留在上面（上面的留白是呼吸，主角和说明之间的空洞是缺陷）
      const m = await measureHero(p), gap = capTop - 3 - m.bottom / m.u;
      if (gap > 1) { P = compose(r.brief, spec, { ...zone, T: zone.T + gap }, k); await show(P); }
      o = { ...o, poster: P };
    } else await show(o.poster);
    const qa = await p.evaluate(({ minPx, exempt }) => {
      const texty = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      const all = [...document.querySelectorAll('body *')], skip = e => exempt.some(x => e.closest(x));
      return { small: all.filter(e => !skip(e) && texty(e) && parseFloat(getComputedStyle(e).fontSize) < minPx - .5).map(e => e.textContent.trim().slice(0, 12)), focus: document.querySelectorAll('.focus').length };
    }, { minPx, exempt: E.min_exempt });
    if (qa.small.length) errs.push(`${fid} 字太小（手机上 < ${T.min_pt}pt）：${qa.small.join(' / ')}`);
    if (qa.focus !== 1) errs.push(`${fid} 强调色应只有 1 处，现在 ${qa.focus} 处`);
    if (process.env.POSTER_DEBUG) console.log(fid, JSON.stringify(await p.evaluate(() => [...document.querySelectorAll('.x-block, .x-cap, .gl.back span')].map(e => { const r = e.getBoundingClientRect(); return [e.className, Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)]; }))));
    const vis = await visibility(p); errs.push(...judge(vis, E.check, fid, false), ...await captionClash(p, fid, .12), ...await outOfCanvas(p, fid), ...(o.auto_checks === false ? [] : await designCheck(p, fid)), ...await ipmark.check(p, T.ip_mark, fid));
    const f = path.join(outDir, o.out || fid + '.png'); await p.screenshot({ path: f }); await p.close(); ipmark.stamp(f, T.ip_mark, { Title: (o.poster.caption?.title || '').replace(/\n/g, '') });
    console.log(`${fid} 海报式 · ${theme} → ${f}  (${CV.w * T.dpr}×${CV.h * T.dpr})，大字露出 ${vis.glyphs.map(r => Math.round(r * 100) + '%').join(' / ')}，主体露出 ${Math.round(vis.subject * 100)}%`);
  }
  await b.close();
  errs.forEach(e => console.log('✗ ' + e));
  console.log(errs.length ? `海报式自检 ${errs.length} 项不过` : '海报式自检通过');
  if (errs.length) process.exitCode = 1;
}
main();
