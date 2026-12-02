// 短视频画面（2026-12-01 v0.1）：node scripts/render_video.js frames-need.json outDir [--theme orange-card] [--guides]
// 场景模板 templates/video.json 定画布（9:16）、字号、安全区；颜色只来自 themes/*.json。
// 输入是画面需求单：一句（或同一环的几句）口播一个画面，写观众卡在哪、看完多知道什么、必须看到什么，再写用哪种画面（recipe）和画面里的字（data）。
// 产出：F1.png…（1080×1920，不含字幕；字幕在合成时烧进字幕带）、frames.json（画面顺序和对应的口播句）、preview.png（一排缩略 + 安全区示意）。
// 自检：内容不出安全区、字不小于 min_pt、焦点（强调色）只有一处、画面标题 ≤12 字、需求三项写全、画面对应的口播句存在。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const ipmark = require('./ipmark');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const opt = (a, k, d) => { const i = a.indexOf(k); return i >= 0 ? a.splice(i, 2)[1] : d; };
const flag = (a, k) => { const i = a.indexOf(k); return i >= 0 ? (a.splice(i, 1), true) : false; };
const py = (...a) => execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), a).toString();
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const len = s => [...String(s).replace(/\s/g, '')].length;
// 把一句里的焦点词包成强调色（只包第一次出现）
const hot = (s, h) => h && String(s).includes(h) ? esc(s).replace(esc(h), `<b class="focus">${esc(h)}</b>`) : esc(s);
const svg = (base, f) => 'data:image/svg+xml;base64,' + fs.readFileSync(path.resolve(base, f)).toString('base64');

// 六种画面。每种只管自己中间那块，眉题、标题、出处由 frame() 统一排
const R = {
  hook: (d, b) => `<div class="hook"><div class="mega">${d.lines.map(l => `<div>${hot(l, d.hot)}</div>`).join('')}</div>
    <div class="subj"><img src="${svg(b, d.subject)}">${d.chip ? `<span class="chip">${esc(d.chip)}</span>` : ''}</div></div>`,
  ask: (d, b) => `<div class="hook ask"><div class="subj"><img src="${svg(b, d.subject)}"></div><div class="mega">${d.lines.map(l => `<div>${hot(l, d.hot)}</div>`).join('')}</div></div>`,
  spot: (d, b) => { const g = d.ring; return `<div class="spot"><div class="pic" style="aspect-ratio:${g.aspect || 1.2766}"><img src="${svg(b, d.image)}">
    <i class="ring" style="left:${(g.x - g.r) * 100}%;top:${(g.y - g.r * (g.aspect || 1.2766)) * 100}%;width:${g.r * 200}%;aspect-ratio:1"></i></div>
    <div class="lab"><i></i><span class="focus">${esc(d.label)}</span></div></div>`; },
  layers: (d, b) => `<div class="layers">${d.layers.map((L, i) => `<div class="layer${L.hot ? ' hotl' : ''}${L.image ? ' pic1' : ''}">
      <div class="lh"><span class="ln">${i + 1}</span><span class="${L.hot ? 'focus' : ''}">${esc(L.name)}</span><em>${esc(L.note)}</em></div>
      ${L.image ? `<img src="${svg(b, L.image)}">` : ''}${L.rows ? `<ul>${L.rows.map(r => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}</div>`).join('')}
    ${d.arrow ? `<div class="arrow">${esc(d.arrow)}</div>` : ''}</div>`,
  quote: d => `<div class="quote"><div class="qt">${hot('“' + d.quote + '”', d.hot)}</div>${d.plain ? `<div class="plain">${esc(d.plain)}</div>` : ''}</div>`,
  ui: d => `<div class="ui"><div class="draft"><i></i><i></i><i></i></div>
    ${d.rows.map(r => `<div class="row${r.hot ? ' hotr' : ''}"><span class="${r.hot ? 'focus' : ''}">${esc(r.t)}</span>${r.on !== undefined ? `<span class="sw${r.on ? ' on' : ''}"><i></i></span>` : `<span class="v">${esc(r.v || '')} ›</span>`}</div>`).join('')}
    <div class="btn">${esc(d.button || '发表')}</div>${d.note ? `<div class="unote">${esc(d.note)}</div>` : ''}</div>`,
};

function frame(F, i, n, T, base, ip) {
  const d = F.data, S = T.safe.content;
  return `<div class="safe" style="left:${S.x}px;top:${S.y}px;width:${S.w}px;height:${S.h}px">
    <div class="kick"><span>${esc(d.kicker || '')}</span><span>${String(i + 1).padStart(2, '0')} / ${String(n).padStart(2, '0')}</span></div>
    ${d.head ? `<div class="head">${esc(d.head)}</div>` : ''}
    <div class="body">${R[F.recipe](d, base)}</div>
    ${d.source ? `<div class="src">${esc(d.source)}</div>` : ''}</div>${ip}`;
}

const CSS = (T) => `*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1920px;overflow:hidden}
body{background:var(--page);color:var(--m-text);font-family:var(--font-zh);position:relative}
.safe{position:absolute;display:flex;flex-direction:column;gap:var(--sp-m);container-type:inline-size}
.kick{display:flex;justify-content:space-between;font-family:var(--font-mono);font-size:var(--fs-note);color:var(--m-sub);border-bottom:2px solid var(--m-rule);padding-bottom:var(--sp-s);letter-spacing:.04em}
.head{font-size:var(--fs-head);font-weight:300;line-height:1.15;letter-spacing:-.01em}
.body{flex:1;display:flex;flex-direction:column;justify-content:safe center;min-height:0}
.src{font-size:var(--fs-note);color:var(--m-sub);border-top:2px solid var(--m-rule);padding-top:var(--sp-s)}
.focus{color:var(--hot);font-weight:inherit}
b.focus{font-weight:inherit}
.hook{display:flex;flex-direction:column;gap:var(--sp-l)}
.mega{font-size:var(--fs-mega);font-weight:800;line-height:1.08;letter-spacing:-.03em}
.hook .mega div:nth-child(2){font-size:.72em;font-weight:300}
.subj{position:relative;align-self:flex-end;width:70%;margin-bottom:40px}
.subj img{width:100%;display:block;filter:grayscale(1) contrast(1.05)}
.ask .subj{align-self:flex-start;width:62%}
.chip{position:absolute;left:-6%;bottom:-7%;font-size:var(--fs-body);background:var(--m-text);color:var(--page);padding:12px 26px;border-radius:999px;font-weight:600}
.spot{display:flex;flex-direction:column;gap:var(--sp-m)}
.pic{position:relative;width:90%}
.pic img{width:100%;height:100%;display:block;filter:grayscale(1)}
.ring{position:absolute;border:8px solid var(--hot);border-radius:50%;box-shadow:0 0 0 14px rgba(0,0,0,.25)}
.lab{display:flex;align-items:center;gap:var(--sp-s);font-size:var(--fs-big);font-weight:600}
.lab i{width:60px;height:4px;background:var(--hot)}
.layers{display:flex;flex-direction:column;gap:var(--sp-xs)}
.layer{border:2px solid var(--m-rule);padding:var(--sp-m);display:flex;flex-direction:column;gap:var(--sp-s)}
.layer.pic1{flex-direction:row;align-items:center;justify-content:space-between}.layer img{width:260px;filter:grayscale(1);opacity:.85}
.layer.hotl{border-color:var(--hot);border-width:5px;background:var(--hot-tint)}
.lh{display:flex;align-items:baseline;gap:var(--sp-s);font-size:var(--fs-big);font-weight:600;flex-wrap:wrap}
.lh em{font-style:normal;font-size:var(--fs-note);color:var(--m-sub);font-weight:400;width:100%}
.ln{font-family:var(--font-mono);font-size:var(--fs-note);color:var(--m-sub)}
.layer ul{list-style:none;font-family:var(--font-mono);font-size:var(--fs-body);line-height:1.5}
.layer li:before{content:'· ';color:var(--m-sub)}
.arrow{font-size:var(--fs-big);font-weight:600;padding:var(--sp-xs) 0 var(--sp-xs) var(--sp-m);border-left:5px solid var(--m-text)}
.quote{display:flex;flex-direction:column;gap:var(--sp-l)}
.qt{font-size:var(--fs-big);line-height:1.7;font-weight:300}
.qt b.focus{font-weight:700;background:var(--hot-tint);box-shadow:inset 0 -.18em 0 var(--hot)}
.plain{font-size:var(--fs-big);font-weight:700;border-left:8px solid var(--m-text);padding-left:var(--sp-m)}
.ui{border:2px solid var(--m-rule);border-radius:36px;padding:var(--sp-m);display:flex;flex-direction:column;gap:6px;background:var(--m-fill)}
.bar{display:flex;justify-content:space-between;font-size:var(--fs-body);color:var(--m-sub);padding-bottom:var(--sp-s)}
.draft{display:flex;gap:14px;margin-bottom:var(--sp-xs)}.draft i{width:120px;height:150px;background:var(--m-chipbg);border-radius:10px}
.row{display:flex;justify-content:space-between;align-items:center;font-size:var(--fs-body);padding:16px 18px;border-bottom:2px solid var(--m-rule)}
.row .v{color:var(--m-sub)}
.row.hotr{outline:7px solid var(--hot);outline-offset:4px;border-radius:12px;border-bottom-color:transparent;font-weight:700}
.sw{width:110px;height:62px;border-radius:31px;background:var(--m-chipbg);position:relative;border:2px solid var(--m-rule)}
.sw i{position:absolute;top:5px;left:6px;width:48px;height:48px;border-radius:50%;background:var(--m-sub)}
.sw.on{background:var(--m-text)}.sw.on i{left:auto;right:6px;background:var(--page)}
.btn{margin-top:var(--sp-s);text-align:center;font-size:var(--fs-body);font-weight:700;background:var(--m-chipbg);border-radius:14px;padding:22px}
.unote{font-size:var(--fs-note);color:var(--m-sub);text-align:center;margin-top:var(--sp-s)}`;

function checkNeed(N, T, scriptLines) {
  const e = [];
  for (const F of N.frames) {
    if (!R[F.recipe]) e.push(`${F.id} 的画面 ${F.recipe} 不存在（有：${Object.keys(R).join('、')}）`);
    for (const k of ['viewer_before', 'after_seeing', 'must_see']) if (!F.need?.[k]) e.push(`${F.id} 需求缺 ${k}`);
    if (F.data.head && len(F.data.head) > 12) e.push(`${F.id} 画面标题 ${len(F.data.head)} 字，不超过 12 字`);
    if (/[「」『』]/.test(JSON.stringify(F.data))) e.push(`${F.id} 画面里的字用了「」，改 “”`);
    if (scriptLines) for (const l of F.lines || []) if (!scriptLines.includes(l)) e.push(`${F.id} 对应的口播句 ${l} 不在口播稿里`);
  }
  if (scriptLines) { const used = new Set(N.frames.flatMap(F => F.lines || [])); for (const l of scriptLines) if (!used.has(l)) e.push(`口播句 ${l} 没有画面`); }
  return e;
}

async function main() {
  const a = process.argv.slice(2), cli = opt(a, '--theme', null), guides = flag(a, '--guides');
  const [needFile, outDir] = a, base = path.dirname(path.resolve(needFile)), N = JSON.parse(fs.readFileSync(needFile, 'utf8'));
  const T = JSON.parse(fs.readFileSync(path.join(ROOT, 'templates', 'video.json'), 'utf8')), C = T.canvas.main;
  const theme = cli || N.theme?.name || 'orange-card';
  const script = N.script && fs.existsSync(path.resolve(base, N.script)) ? JSON.parse(fs.readFileSync(path.resolve(base, N.script), 'utf8')) : null;
  const errs = checkNeed(N, T, script?.lines.map(l => l.id)), warn = script ? [] : ['没找到口播稿，跳过“每句都有画面”的检查'];
  errs.push(...JSON.parse(py(path.join(HERE, 'palette.py'), 'check', theme)));
  const sizes = py(path.join(HERE, 'scene.py'), 'video', 'main'), minPx = +sizes.match(/--min-px:(\d+)px/)[1];
  const colors = py(path.join(HERE, 'tokens_css.py'), theme, T.surface), ipcss = fs.readFileSync(path.join(ROOT, 'styles', 'ipmark.css'), 'utf8');
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(), files = [];
  for (const [i, F] of N.frames.entries()) {
    const p = await b.newPage({ viewport: { width: C.w, height: C.h }, deviceScaleFactor: T.dpr });
    const ip = ipmark.html(T.ip_mark, C.w, ipmark.toneOf(ROOT, theme), i);
    await p.setContent(`<html><head><meta charset="utf-8"><style>${colors}${sizes}${CSS(T)}${ipcss}</style></head><body>${frame(F, i, N.frames.length, T, base, ip)}</body></html>`);
    await p.evaluate(() => document.fonts.ready);
    const qa = await p.evaluate(({ minPx, S }) => {
      const all = [...document.querySelectorAll('.safe *')], texty = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      const small = all.filter(e => texty(e) && parseFloat(getComputedStyle(e).fontSize) < minPx - .5).map(e => e.textContent.trim().slice(0, 10));
      const out = all.filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.left < S.x - 1 || r.top < S.y - 1 || r.right > S.x + S.w + 1 || r.bottom > S.y + S.h + 1); }).map(e => (e.className || e.tagName) + '：' + e.textContent.trim().slice(0, 8));
      const body = document.querySelector('.body'), over = Math.max(0, body.scrollHeight - body.clientHeight);
      return { small, out, over, focus: document.querySelectorAll('.focus').length };
    }, { minPx, S: T.safe.content });
    if (qa.small.length) errs.push(`${F.id} 字太小（手机上 < ${T.min_pt}pt）：${qa.small.join(' / ')}`);
    if (qa.out.length) errs.push(`${F.id} 有东西出了安全区：${[...new Set(qa.out)].slice(0, 4).join('，')}`);
    if (qa.over > 1) errs.push(`${F.id} 内容比画面高 ${qa.over}px：删字或换画面`);
    if (qa.focus !== 1) errs.push(`${F.id} 焦点（强调色）应只有 1 处，现在 ${qa.focus} 处`);
    errs.push(...await ipmark.check(p, T.ip_mark, F.id));
    const f = path.join(outDir, F.id + '.png'); await p.screenshot({ path: f }); await p.close(); files.push(f);
    ipmark.stamp(f, T.ip_mark, { Title: script?.title || F.id });
    console.log(`${F.id} ${F.recipe} → ${f}`);
  }
  fs.writeFileSync(path.join(outDir, 'frames.json'), JSON.stringify({ template: T.version, theme, frames: N.frames.map((F, i) => ({ id: F.id, file: path.basename(files[i]), lines: F.lines })) }, null, 1));
  // 预览：每张缩到手机上的大小，叠上安全区（字幕带、平台按钮区）示意
  const img = f => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64'), k = 220 / C.w, Sb = T.safe.subtitle;
  const P = await b.newPage({ viewport: { width: 260 * files.length + 40, height: 600 }, deviceScaleFactor: 2 });
  await P.setContent(`<html><head><meta charset="utf-8"><style>${colors}body{margin:0;padding:20px;background:#2a2622;display:flex;gap:40px;font-family:var(--font-zh)}
    .f{position:relative;width:220px;height:${C.h * k}px}.f img{width:100%;display:block;border-radius:8px}
    .z{position:absolute;left:0;right:0;border:1px dashed rgba(255,255,255,.5);color:#fff;font-size:10px;padding:2px 4px}
    .t{color:#ddd;font-size:12px;margin-top:6px}</style></head><body>${files.map((f, i) => `<div><div class="f"><img src="${img(f)}">
    ${guides ? `<div class="z" style="top:${Sb.y * k}px;height:${Sb.h * k}px">字幕带</div><div class="z" style="top:${T.safe.platform_bottom * k}px;bottom:0;background:rgba(0,0,0,.35)">平台文案和按钮</div>` : ''}</div>
    <div class="t">${N.frames[i].id} · ${N.frames[i].lines.join(' ')}</div></div>`).join('')}</body></html>`);
  await P.screenshot({ path: path.join(outDir, 'preview.png'), fullPage: true });
  await b.close();
  warn.forEach(w => console.log('! ' + w)); errs.forEach(e => console.log('✗ ' + e));
  console.log(errs.length ? `短视频画面自检 ${errs.length} 项不过` : '短视频画面自检通过');
  if (errs.length) process.exitCode = 1;
}
main();
