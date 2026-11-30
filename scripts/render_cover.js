// 推文封面：node scripts/render_cover.js cover.json outDir [--theme orange] [--variant metaphor] [--text 正文.md] [--title 标题]
// 场景模板 templates/cover.json 定画布和字号规则；颜色只来自 themes/*.json；样式 styles/cover.css 只用变量。
// 每个方案出三样：<方案>-235.png（2.35:1 主图）、<方案>-1x1.png（1:1 分享图）、<方案>-upload.png（两张拼成一张，公众号只收一张封面时上传它，裁剪框写在 covers.json）。
// 另出 preview.png：三个方案按手机上的真实显示大小摆在一起，给本人挑。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const opt = (a, k, d) => { const i = a.indexOf(k); return i >= 0 ? a.splice(i, 2)[1] : d; };
const norm = s => String(s).replace(/[\s“”"「」『』·]/g, '');

// 标题断行：封面字在中部标点处断一次（设计规则 5），不留单字孤行
function lines(t, max) {
  const marks = [...t.matchAll(/[，、：；,]/g)].map(m => m.index + 1);
  if (!marks.length || max < 2) return [t];
  const mid = t.length / 2, at = marks.reduce((a, b) => Math.abs(b - mid) < Math.abs(a - mid) ? b : a);
  return [t.slice(0, at), t.slice(at)];
}
const hot = (t, f) => f && t.includes(f) ? esc(t).replace(esc(f), `<span class="c-hot focus">${esc(f)}</span>`) : esc(t);

const LAMP = `<svg class="c-lamp" viewBox="0 0 60 64" fill="none" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M30 0v20" stroke="currentColor"/><path class="shade" d="M14 46 Q14 22 30 22 Q46 22 46 46 Z"/><circle class="bulb" cx="30" cy="50" r="9"/></svg>`;
const VIS = {
  lamp_meter: (c, labels) => `<div><div class="c-pair">
      <div class="c-obj">${LAMP}<div class="c-switch"></div></div>
      <div class="c-obj"><div class="c-meter focus"><span class="win">${esc(c.metaphor.on.readout)}</span><span class="disc"></span></div></div>
    </div>${labels ? `<div class="c-pair" style="margin-top:calc(var(--u) * 4);align-items:baseline">
      <div class="c-label off" style="width:calc(var(--u) * 30);text-align:center"><b>${esc(c.metaphor.off.name)}</b>${esc(c.metaphor.off.state)}</div>
      <div class="c-label on" style="width:calc(var(--u) * 36);text-align:center"><b>${esc(c.metaphor.on.name)}</b>${esc(c.metaphor.on.state)}</div></div>` : ''}</div>`,
  image_layers: (c, labels) => `<div><div class="c-stack">
      <div class="c-photo"><i class="sun"></i><i class="hill"></i><span class="mark">${esc(c.layers.off.mark)}</span></div>
      <div class="c-file focus"><span class="bars"><i></i><i></i><i></i></span><span class="v">${esc(c.layers.on.readout)}</span></div>
    </div>${labels ? `<div class="c-legend"><div class="c-label off"><b>${esc(c.layers.off.name)}</b>${esc(c.layers.off.state)}</div><div class="c-label on"><b>${esc(c.layers.on.name)}</b>${esc(c.layers.on.state)}</div></div>` : ''}</div>`,
};

function page(T, c, v, kind, vars) {
  const V = T.variants[v], C = T.canvas[kind], ls = lines(c.cover_text, T.text.lines_max);
  const titleFocus = V.visual === 'question' ? c.focus : null;       // 一张图一个焦点：有符号时焦点给符号，标题不上渐变
  const title = `<div class="c-title">${ls.map(l => hot(l, titleFocus)).join('\n')}</div>`;
  let body;
  if (kind === 'feed') {
    const text = `<div>${c.eyebrow ? `<div class="c-eyebrow">${esc(c.eyebrow)}</div>` : ''}${title}</div>`;
    body = V.visual === 'question' ? text : text + VIS[V.visual](c, true);
  } else body = V.share === 'title' ? title : VIS[V.visual](c, false);
  const cls = kind === 'feed' ? `c-feed${V.visual === 'question' ? ' c-solo' : ''}` : 'c-share';
  return `<html><head><meta charset="utf-8"><style>${vars}</style></head><body class="${cls}"><div class="c-wrap">${body}</div></body></html>`;
}

function sizeVars(T, kind) {
  const f = T.canvas.feed, C = T.canvas[kind], k = f.view_pt / f.w, r = C.h / f.h;   // 字号按 2.35:1 在手机上的显示倒推，1:1 等比放大
  const v = { '--W': `${C.w}px`, '--H': `${C.h}px`, '--u': `${C.h / 100}px`, '--pad-x': `${Math.round(C.w * T.pad_ratio.x)}px`, '--pad-y': `${Math.round(C.h * T.pad_ratio.y)}px` };
  for (const [n, pt] of Object.entries(T.read_pt)) v[`--fs-${n}`] = `${Math.round(pt / k * r)}px`;
  return { css: ':root{' + Object.entries(v).map(([a, b]) => `${a}:${b}`).join(';') + '}', minPx: Math.round(T.min_pt / k) };
}

async function main() {
  const a = process.argv.slice(2), theme = opt(a, '--theme', 'orange'), only = opt(a, '--variant', null), textFile = opt(a, '--text', null), artTitle = opt(a, '--title', '');
  const [specFile, outDir] = a, c = JSON.parse(fs.readFileSync(specFile, 'utf8')), T = JSON.parse(fs.readFileSync(path.join(ROOT, 'templates', 'cover.json'), 'utf8'));
  const errs = [];
  // 文字检查：封面字字数；所有上图的字都是正文原话（叫法一致，D9）
  if ([...c.cover_text].length > T.text.cover_text_max) errs.push(`封面字 ${[...c.cover_text].length} 字，超过 ${T.text.cover_text_max}`);
  if (textFile) {
    const text = norm(fs.readFileSync(textFile, 'utf8'));
    const words = [c.cover_text, c.focus, c.metaphor?.off.name, c.metaphor?.off.state, c.metaphor?.on.name, c.metaphor?.on.state, c.metaphor?.on.readout, c.layers?.off.name, c.layers?.off.state, c.layers?.off.mark, c.layers?.on.name, c.layers?.on.state].filter(Boolean);
    for (const w of words) if (!text.includes(norm(w))) errs.push(`「${w}」正文里没有，图和正文叫法要一致`);
  }
  const css = fs.readFileSync(path.join(ROOT, 'styles', 'cover.css'), 'utf8');
  const colors = execFileSync('python3', [path.join(HERE, 'tokens_css.py'), theme, T.surface]).toString();
  const variants = Object.keys(T.variants).filter(v => !only || v === only);
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(), meta = {};
  for (const v of variants) {
    const files = {};
    for (const kind of ['feed', 'share']) {
      const C = T.canvas[kind], sz = sizeVars(T, kind);
      const p = await b.newPage({ viewport: { width: C.w, height: C.h }, deviceScaleFactor: T.dpr });
      await p.setContent(page(T, c, v, kind, colors + sz.css + css)); await p.evaluate(() => document.fonts.ready);
      const qa = await p.evaluate(({ minPx, feed }) => {
        const W = innerWidth, H = innerHeight, all = [...document.querySelectorAll('.c-wrap *')];
        const small = feed ? all.filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < minPx).map(e => e.textContent.trim().slice(0, 10)) : [];
        const bad = r => r.width && (r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1);
        const out = all.filter(e => { if (bad(e.getBoundingClientRect())) return true; const t = [...e.childNodes].find(n => n.nodeType === 3 && n.textContent.trim()); if (!t) return false; const R = document.createRange(); R.selectNodeContents(t); return bad(R.getBoundingClientRect()); }).map(e => e.className || e.textContent.trim().slice(0, 8));
        return { small, out, focus: document.querySelectorAll('.focus').length };
      }, { minPx: sz.minPx, feed: kind === 'feed' });
      if (qa.small.length) errs.push(`${v}-${kind} 字太小（手机上 < ${T.min_pt}pt）：${qa.small.join(' / ')}`);
      if (qa.out.length) errs.push(`${v}-${kind} 有东西出了画布：${[...new Set(qa.out)].join(' ')}`);
      if (qa.focus !== 1) errs.push(`${v}-${kind} 焦点应只有 1 个，现在 ${qa.focus} 个`);
      const f = path.join(outDir, `${v}-${kind === 'feed' ? '235' : '1x1'}.png`);
      await p.screenshot({ path: f }); await p.close(); files[kind] = f;
      console.log(`${v} ${kind} → ${f}  (${C.w * T.dpr}×${C.h * T.dpr})`);
    }
    // 上传用拼图：上 2.35:1、下 1:1 居中，裁剪框按比例写进 covers.json（公众号接口 pic_crop_235_1 / pic_crop_1_1）
    const F = T.canvas.feed, S = T.canvas.share, H = F.h + S.h, x0 = (F.w - S.w) / 2;
    const p = await b.newPage({ viewport: { width: F.w, height: H }, deviceScaleFactor: T.dpr });
    const img = f => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64');
    await p.setContent(`<html><head><style>${colors}body{margin:0;background:var(--page)}img{display:block}</style></head><body><img src="${img(files.feed)}" width="${F.w}" height="${F.h}"><img src="${img(files.share)}" width="${S.w}" height="${S.h}" style="margin-left:${x0}px"></body></html>`);
    const up = path.join(outDir, `${v}-upload.png`); await p.screenshot({ path: up }); await p.close();
    const r6 = n => +n.toFixed(6);
    meta[v] = { label: T.variants[v].label, feed: path.basename(files.feed), share: path.basename(files.share), upload: path.basename(up),
      pic_crop_235_1: `0_0_1_${r6(F.h / H)}`, pic_crop_1_1: `${r6(x0 / F.w)}_${r6(F.h / H)}_${r6((x0 + S.w) / F.w)}_1` };
  }
  fs.writeFileSync(path.join(outDir, 'covers.json'), JSON.stringify({ template: T.version, theme, cover_text: c.cover_text, variants: meta }, null, 1));
  // 预览：按手机上的真实显示大小（2.35:1 宽 343pt，1:1 宽 56pt）摆出信息流卡片和转发卡片
  const P = await b.newPage({ viewport: { width: 390 * variants.length + 40, height: 600 }, deviceScaleFactor: 2 });
  const paper = execFileSync('python3', [path.join(HERE, 'tokens_css.py'), theme, 'paper']).toString();
  const col = v => `<div class="col"><div class="tag">${esc(T.variants[v].label)}</div>
    <div class="feed"><img src="${'data:image/png;base64,' + fs.readFileSync(path.join(outDir, meta[v].feed)).toString('base64')}"><div class="t">${esc(artTitle || c.cover_text)}</div></div>
    <div class="cap">转发给朋友时</div><div class="share"><div><div class="t">${esc(artTitle || c.cover_text)}</div><div class="s">三桥君</div></div><img src="${'data:image/png;base64,' + fs.readFileSync(path.join(outDir, meta[v].share)).toString('base64')}"></div></div>`;
  await P.setContent(`<html><head><meta charset="utf-8"><style>${paper}*{box-sizing:border-box;margin:0}body{background:var(--m-chipbg);font-family:var(--font-zh);color:var(--m-text);padding:20px;display:flex;gap:0;align-items:flex-start}
    .col{width:390px;padding:0 23px}.tag{font-size:15px;font-weight:800;margin:4px 0 12px}.feed{background:var(--m-fill);border-radius:10px;overflow:hidden;box-shadow:var(--m-shadow)}.feed img{width:344px;display:block}
    .feed .t{font-size:16px;font-weight:700;padding:10px 12px 12px;line-height:1.4}.cap{font-size:12px;color:var(--m-sub);margin:18px 0 6px}
    .share{background:var(--m-fill);border-radius:8px;padding:12px;display:flex;gap:10px;align-items:center;width:260px;box-shadow:var(--m-shadow)}.share>div{flex:1}.share .t{font-size:14px;line-height:1.4}.share .s{font-size:11px;color:var(--m-sub);margin-top:6px}.share img{width:56px;height:56px;border-radius:2px}</style></head>
    <body>${variants.map(col).join('')}</body></html>`);
  const h = await P.evaluate(() => Math.ceil(Math.max(...[...document.querySelectorAll('.col')].map(e => e.getBoundingClientRect().bottom))) + 24);
  await P.screenshot({ path: path.join(outDir, 'preview.png'), clip: { x: 0, y: 0, width: 390 * variants.length + 40, height: h } });
  await b.close();
  errs.forEach(e => console.log('✗ ' + e));
  console.log(errs.length ? `封面自检 ${errs.length} 项不过` : '封面自检通过');
  if (errs.length) process.exitCode = 1;
}
main();
