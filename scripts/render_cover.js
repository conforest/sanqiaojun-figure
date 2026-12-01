// 推文封面：node scripts/render_cover.js cover-need.json outDir [--theme orange] [--variant metaphor] [--text 正文.md] [--title 标题]
// 场景模板 templates/cover.json 定画布和字号规则；颜色只来自 themes/*.json；样式 styles/cover.css 只用变量。
// 输入是封面的配图原始需求（cover-need.json，C1 = 2.35:1、C2 = 1:1，两个独立需求），字段同配图节点；本脚本是能读这份需求的一个作图 skill。
// 每个方案出三样：<方案>-235.png、<方案>-1x1.png、<方案>-upload.png（3.35:1 横拼：左 2.35:1、右 1:1，公众号「编辑封面」里各框各的，裁剪框写在 covers.json）。
// 另出 preview.png：三个方案按手机上的真实显示大小摆在一起，给本人挑。
const fs = require('fs'), fs_ = fs, path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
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

// 需求 → 作图参数：只取需求里写明的元素，不新写字
function fromNeed(N) {
  const node = slot => N.nodes.find(n => n.slot === slot), el = (n, k) => n && n.elements.find(e => e.key === k);
  const F = node('feed'), S = node('share'), t = el(F, 'title'), off = el(F, 'off'), on = el(F, 'on');
  return {
    styles: { feed: F.form.styles || {}, share: S.form.styles || {} },
    cover_text: t.content, focus: t.focus_word, eyebrow: el(F, 'eyebrow')?.content,
    share_text: (S?.elements || []).filter(e => e.role === 'text').map(e => e.content),
    metaphor: { off: { name: off.content, state: off.state }, on: { name: on.content, state: on.state, readout: on.readout } },
    layers: { off: { name: off.literal, state: off.state, mark: off.mark }, on: { name: on.literal, state: on.literal_state || on.state, readout: on.readout } },
  };
}
function checkNeed(N) {   // 需求层自检：两个槽位都在、每个元素有出处、每个槽位只有一个焦点
  const e = [];
  for (const slot of ['feed', 'share']) {
    const n = N.nodes.find(x => x.slot === slot);
    if (!n) { e.push(`缺 ${slot} 的需求`); continue; }
    for (const k of ['reader_before', 'after_seeing', 'need_type', 'must_see']) if (!n.need?.[k]) e.push(`${n.fid} 缺 need.${k}`);
    n.elements.forEach(x => { if (!x.source?.length) e.push(`${n.fid} 元素「${x.content}」没写出处`); });
    const f = n.elements.filter(x => x.emphasis === '焦点').length; if (f !== 1) e.push(`${n.fid} 焦点应只有 1 个，现在 ${f} 个`);
  }
  return e;
}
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

// D 图文穿插：大字两层（主体后面一层黑字、主体前面一层只显示焦点字），中间夹主体图
function poster(P, kind, base) {
  const chars = [...P.display], n = chars.length, feed = kind === 'feed';
  const fs = feed ? 80 : 80;                                       // 字高占画布高的百分比（--u = 画布高 / 100）
  const pos = i => feed ? (n === 1 ? 'left:50%;transform:translateX(-50%)' : i === 0 ? 'left:24%' : 'right:1%') : 'right:-6%';
  const inFront = P.in_front !== false;   // false：焦点字整个放在主体后面（1:1 小图，主体要露全）
  const glyphs = cls => `<div class="gl ${cls}" style="font-size:calc(var(--u) * ${fs})">${chars.map((ch, i) => `<span class="${ch === P.front ? 'hot' + ((cls === 'front') === inFront ? ' focus' : '') : ''}" style="${pos(i)};top:calc(var(--u) * ${feed ? 1 : 10})">${esc(ch)}</span>`).join('')}</div>`;
  const src = 'data:image/svg+xml;base64,' + fs_.readFileSync(path.join(base, P.subject.image)).toString('base64');
  const subj = `<img class="subj" src="${src}" style="${feed ? 'left:60%;' : 'left:38%;'}height:${feed ? 92 : 96}%">`;
  const deco = feed
    ? `<i class="ring" style="left:calc(60% - var(--u) * 46);top:calc(var(--u) * 20);width:calc(var(--u) * 92);height:calc(var(--u) * 92)"></i><i class="dot" style="left:calc(var(--u) * 6);top:calc(var(--u) * 8)"></i><div class="rules" style="left:0;top:calc(var(--u) * 30)">${'<i style="width:calc(var(--u) * 14)"></i>'.repeat(3)}</div><div class="rules" style="right:0;top:calc(var(--u) * 10)">${'<i style="width:calc(var(--u) * 10)"></i>'.repeat(3)}</div>`
    : `<i class="ring" style="left:calc(var(--u) * 4);top:calc(var(--u) * 26);width:calc(var(--u) * 64);height:calc(var(--u) * 64)"></i><i class="dot" style="left:calc(var(--u) * 8);top:calc(var(--u) * 8)"></i>`;
  const sub = feed && P.subline ? `<div class="sub" style="left:calc(var(--u) * 6);bottom:calc(var(--u) * 4)">${P.subline.split(/[，,]/).map(esc).join('<b>·</b>')}</div>` : '';
  const grain = `<svg class="grain" width="100%" height="100%"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2"/><feColorMatrix type="saturate" values="0"/></filter><rect width="100%" height="100%" filter="url(#n)" opacity=".25"/></svg>`;
  return deco + glyphs('back') + subj + (inFront ? glyphs('front') : '') + sub + grain;
}

function page(T, c, v, kind, vars) {
  if (T.variants[v].visual === 'poster') return `<html><head><meta charset="utf-8"><style>${vars}</style></head><body class="c-${kind} c-poster"><div class="c-wrap">${poster(c.styles[kind].poster, kind, c.base)}</div></body></html>`;
  const V = T.variants[v], C = T.canvas[kind], ls = lines(c.cover_text, T.text.lines_max);
  const titleFocus = V.visual === 'question' ? c.focus : null;       // 一张图一个焦点：有符号时焦点给符号，标题不上渐变
  const title = `<div class="c-title">${ls.map(l => hot(l, titleFocus)).join('\n')}</div>`;
  let body;
  if (kind === 'feed') {
    const text = `<div>${c.eyebrow ? `<div class="c-eyebrow">${esc(c.eyebrow)}</div>` : ''}${title}</div>`;
    body = V.visual === 'question' ? text : text + VIS[V.visual](c, true);
  } else body = VIS[V.share](c, false);   // 1:1 按 C2 需求：只放符号
  const cls = kind === 'feed' ? `c-feed${V.visual === 'question' ? ' c-solo' : ''}` : 'c-share';
  return `<html><head><meta charset="utf-8"><style>${vars}</style></head><body class="${cls}"><div class="c-wrap">${body}</div></body></html>`;
}

function sizeVars(T, kind) {
  const f = T.canvas.feed, C = T.canvas[kind], k = f.view_pt / f.w, r = C.h / f.h;   // 字号按 2.35:1 在手机上的显示倒推，1:1 等比放大
  const v = { '--W': `${C.w}px`, '--H': `${C.h}px`, '--u': `${C.h / 100}px`, '--pad-x': `${Math.round(C.w * T.pad_ratio.x)}px`, '--pad-y': `${Math.round(C.h * T.pad_ratio.y)}px` };
  for (const [n, pt] of Object.entries(T.read_pt)) v[`--fs-${n}`] = `${Math.round(pt / k * r)}px`;
  return { css: ':root{' + Object.entries(v).map(([a, b]) => `${a}:${b}`).join(';') + '}', minPx: Math.round(T.min_pt / k) };
}

// 穿插检查（2026-11-30）：字和主体都要认得出。把要量的东西涂黑、挡它的东西涂白，数黑像素，算露出比例
const darkCount = buf => +execFileSync('python3', ['-c', 'import sys,io;from PIL import Image;im=Image.open(io.BytesIO(sys.stdin.buffer.read())).convert("L");print(sum(im.histogram()[:60]))'], { input: buf }).toString();
async function visibility(p) {
  // 量图专用的临时样式（黑 = 要量的东西，白 = 挡它的东西），只在这里用，不进成图
  const shot = async css => { await p.evaluate(c => { const t = document.createElement('style'); t.dataset.vis = 1; t.textContent = c; document.head.appendChild(t); }, css); const b = await p.screenshot(); await p.evaluate(() => document.querySelectorAll('style[data-vis]').forEach(e => e.remove())); return darkCount(b); };
  const base = 'body{background:#fff!important}.c-poster .c-wrap *{visibility:hidden!important}';
  const show = (sel, color) => `.c-poster .c-wrap ${sel}{visibility:visible!important;${color === 'subj-black' ? 'filter:brightness(0)!important' : color === 'subj-white' ? 'filter:brightness(0) invert(1)!important' : `color:${color}!important`}}`;
  const n = await p.evaluate(() => document.querySelectorAll('.gl.back span').length);
  const front = await p.evaluate(() => [...document.querySelectorAll('.gl.front span')].map(e => e.classList.contains('hot')));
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

async function main() {
  const a = process.argv.slice(2), theme = opt(a, '--theme', 'orange'), only = opt(a, '--variant', null), textFile = opt(a, '--text', null), artTitle = opt(a, '--title', '');
  const [specFile, outDir] = a, N = JSON.parse(fs.readFileSync(specFile, 'utf8')), c = fromNeed(N), T = JSON.parse(fs.readFileSync(path.join(ROOT, 'templates', 'cover.json'), 'utf8'));
  const errs = checkNeed(N);
  for (const n of N.nodes) { const P = n.form.styles?.poster; if (P && n.slot === 'feed' && ([...P.display].length < 2 || [...P.display].length > 8)) errs.push(`${n.fid} 海报大字 ${[...P.display].length} 个，应 2 到 8 个（短、准、狠）`); }
  if (c.share_text.length) errs.push('1:1 的需求里有文字元素：56pt 下读不出，标题已在卡片上');
  // 文字检查：封面字字数；所有上图的字都是正文原话（叫法一致，D9）
  if ([...c.cover_text].length > T.text.cover_text_max) errs.push(`封面字 ${[...c.cover_text].length} 字，超过 ${T.text.cover_text_max}`);
  if (textFile) {
    const text = norm(fs.readFileSync(textFile, 'utf8'));
    const words = N.nodes.flatMap(n => n.elements.filter(x => x.key !== 'eyebrow').flatMap(x => x.role === 'relation' ? [] : [x.content, x.focus_word, x.literal, x.state, x.literal_state, x.mark, x.readout])).filter(Boolean);
    for (const w of words) if (!text.includes(norm(w))) errs.push(`「${w}」正文里没有，图和正文叫法要一致`);
  }
  const css = fs.readFileSync(path.join(ROOT, 'styles', 'cover.css'), 'utf8');
  const colorsOf = sf => execFileSync('python3', [path.join(HERE, 'tokens_css.py'), theme, sf]).toString(), colors = colorsOf(T.surface);
  c.base = path.dirname(path.resolve(specFile));
  const variants = Object.keys(T.variants).filter(v => !only || v === only);
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(), meta = {};
  for (const v of variants) {
    const files = {};
    for (const kind of ['feed', 'share']) {
      const C = T.canvas[kind], sz = sizeVars(T, kind);
      const p = await b.newPage({ viewport: { width: C.w, height: C.h }, deviceScaleFactor: T.dpr });
      await p.setContent(page(T, c, v, kind, colorsOf(T.variants[v].surface || T.surface) + sz.css + css)); await p.evaluate(() => document.fonts.ready);
      const qa = await p.evaluate(({ minPx, feed }) => {
        const W = innerWidth, H = innerHeight, all = [...document.querySelectorAll('.c-wrap *')];
        const small = feed ? all.filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < minPx).map(e => e.textContent.trim().slice(0, 10)) : [];
        const bad = r => r.width && (r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1);
        const out = document.body.classList.contains('c-poster') ? [] : all.filter(e => !e.closest('.c-photo')).filter(e => { if (bad(e.getBoundingClientRect())) return true; const t = [...e.childNodes].find(n => n.nodeType === 3 && n.textContent.trim()); if (!t) return false; const R = document.createRange(); R.selectNodeContents(t); return bad(R.getBoundingClientRect()); }).map(e => e.className || e.textContent.trim().slice(0, 8));
        return { small, out, focus: document.querySelectorAll('.focus').length };
      }, { minPx: sz.minPx, feed: kind === 'feed' });
      if (qa.small.length) errs.push(`${v}-${kind} 字太小（手机上 < ${T.min_pt}pt）：${qa.small.join(' / ')}`);
      if (qa.out.length) errs.push(`${v}-${kind} 有东西出了画布：${[...new Set(qa.out)].join(' ')}`);
      if (qa.focus !== 1) errs.push(`${v}-${kind} 焦点应只有 1 个，现在 ${qa.focus} 个`);
      if (T.variants[v].visual === 'poster') {
        const vis = await visibility(p), R = T.poster_check;
        vis.glyphs.forEach((r, i) => { if (r < R.glyph_min) errs.push(`${v}-${kind} 第 ${i + 1} 个大字只露出 ${Math.round(r * 100)}%，至少 ${R.glyph_min * 100}%`); });
        const behind = vis.glyphs.some(r => r < R.touch), before = vis.subject < R.touch;   // 两向穿插：主体挡住某个字的一部分，某个字也压住主体的一部分
        if (kind === 'feed' && !(behind && before)) errs.push(`${v}-${kind} 穿插要两向：${behind ? '' : '主体没有挡住任何字；'}${before ? '' : '没有字压在主体前面'}`);
        if (vis.subject < R.subject_min) errs.push(`${v}-${kind} 主体只露出 ${Math.round(vis.subject * 100)}%，至少 ${R.subject_min * 100}%`);
        console.log(`  穿插：大字露出 ${vis.glyphs.map(r => Math.round(r * 100) + '%').join(' / ')}，主体露出 ${Math.round(vis.subject * 100)}%`);
      }
      const f = path.join(outDir, `${v}-${kind === 'feed' ? '235' : '1x1'}.png`);
      await p.screenshot({ path: f }); await p.close(); files[kind] = f;
      console.log(`${v} ${kind} → ${f}  (${C.w * T.dpr}×${C.h * T.dpr})`);
    }
    // 上传用拼图 3.35:1：左 2.35:1、右 1:1，两块各自设计，公众号「编辑封面」里分别框选（接口裁剪框 pic_crop_235_1 / pic_crop_1_1）
    const F = T.canvas.feed, S = T.canvas.share, W = F.w + S.w;
    const p = await b.newPage({ viewport: { width: W, height: F.h }, deviceScaleFactor: T.dpr });
    const img = f => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64');
    await p.setContent(`<html><head><style>body{margin:0;display:flex}img{display:block}</style></head><body><img src="${img(files.feed)}" width="${F.w}" height="${F.h}"><img src="${img(files.share)}" width="${S.w}" height="${S.h}"></body></html>`);
    const up = path.join(outDir, `${v}-upload.png`); await p.screenshot({ path: up }); await p.close();
    const r6 = n => +n.toFixed(6);
    meta[v] = { label: T.variants[v].label, feed: path.basename(files.feed), share: path.basename(files.share), upload: path.basename(up), upload_ratio: `${r6(W / F.h)}:1`,
      pic_crop_235_1: `0_0_${r6(F.w / W)}_1`, pic_crop_1_1: `${r6(F.w / W)}_0_1_1` };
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
