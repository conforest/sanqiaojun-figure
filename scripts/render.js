// 推文图出图：node render.js specs.json outDir [--theme orange]
// 视觉基因（颜色、字体）取 themes/（与课件 course-html-ppt 的 visual-core 主题保持一致）；尺寸、排版规则取 rules.py（按手机阅读倒推）。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const { L, esc, hot } = require('./layouts'), ipmark = require('./ipmark');
const W = JSON.parse(fs.readFileSync(path.join(ROOT, 'templates', 'wechat.json'), 'utf8'));   // IP 水印配置（配色库主题才用背景大字；旧主题仍是底部署名行）
async function main() {
  const argv = process.argv.slice(2), ti = argv.indexOf('--theme'), th0 = ti >= 0 ? argv.splice(ti, 2)[1] : 'orange';
  // --theme 可以直接给这篇的 effects.json：按配色家族取推文那一档明暗
  const theme = th0.endsWith('.json') ? JSON.parse(execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), [path.join(HERE, 'palette.py'), 'resolve', th0, 'wechat']).toString()).name : th0;
  const [specFile, outDir] = argv; let specs = JSON.parse(fs.readFileSync(specFile, 'utf8'));
  // 也能直接吃 image-skill 的 images.json：{images:[{id,type,data,status}]}
  if (specs.images) specs = specs.images.filter(i => i.data && i.mode === 'auto').map(i => ({ id: i.id, type: i.type, data: i.data, surface: i.surface, look: i.look }));
  // 配色库里的主题（带 palette）：叠一层印刷感样式，和小绿书、海报式同一套语言；推文原来的 orange、teal 照旧
  const lib = !JSON.parse(execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), [path.join(HERE, 'palette.py'), 'check', theme]).toString()).some(e => e.includes('不在配色库'));
  const sizes = execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), [path.join(HERE, 'rules.py')]).toString(), css = fs.readFileSync(path.join(ROOT, 'styles', 'post.css'), 'utf8') + (lib ? fs.readFileSync(path.join(ROOT, 'styles', 'post-print.css'), 'utf8') + fs.readFileSync(path.join(ROOT, 'styles', 'ipmark.css'), 'utf8') : '');
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1080, height: 600 }, deviceScaleFactor: 2 });
  for (const s of specs) {
    const surface = s.surface || 'ink';
    const colors = execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), [path.join(HERE, 'tokens_css.py'), theme, surface]).toString() + execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), [path.join(HERE, 'tokens_css.py'), theme, 'paper']).toString().replace(':root', '.p-phone .scr');
    const d = s.data;
    const body = `${lib ? ipmark.html(W.ip_mark, 1080, ipmark.toneOf(ROOT, theme), /^F\d+$/.test(s.id) ? +s.id.slice(1) : specs.indexOf(s)) : ''}<div class="p-title">${hot(d.title)}</div>${d.sub ? `<div class="p-sub">${esc(d.sub)}</div>` : ''}${L[s.type](d, s.look)}${d.answer ? `<div class="p-answer">${hot(d.answer)}</div>` : ''}${lib ? '' : `<div class="p-sign"><b>三桥君</b><span>${esc(d.sign || 'AI 落地记录')}</span></div>`}`;
    const html = `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css}</style></head><body class="${surface}${lib ? ' print' : ''}">${body}</body></html>`;
    await p.setContent(html); await p.evaluate(() => document.fonts.ready);
    // 自检：手机上看得清（最小字号）、只有一个焦点
    const minPx = +sizes.match(/--min-px:(\d+)px/)[1];
    const qa = await p.evaluate((minPx) => {
      const small = [...document.querySelectorAll('body *')].filter(e => !e.closest('.p-sign') && !e.closest('.p-phone') && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(e).fontSize) < minPx).map(e => e.textContent.trim().slice(0, 12));
      const focus = document.querySelectorAll('.focus,.hl').length && document.querySelectorAll('.focus').length;
      return { small, focus };
    }, minPx);
    if (qa.small.length || qa.focus > 1) process.exitCode = 1;
    if (qa.small.length) console.log(`✗ ${s.id} 字太小（手机上 < 13pt）：${qa.small.join(' / ')}`);
    if (qa.focus > 1) console.log(`✗ ${s.id} 焦点不止一个：${qa.focus}`);
    if (lib) { const ie = await ipmark.check(p, W.ip_mark, s.id); ie.forEach(e => console.log('✗ ' + e)); if (ie.length) process.exitCode = 1; }
    const f = path.join(outDir, s.id + '.png');
    const h = await p.evaluate(() => Math.ceil(document.body.getBoundingClientRect().height));
    await p.screenshot({ path: f, clip: { x: 0, y: 0, width: 1080, height: h }, fullPage: true });
    if (lib) ipmark.stamp(f, W.ip_mark, { Title: String(d.title || '').replace(/\[|\]/g, '') });
    console.log(`${s.id} → ${f}  (1080×${h})`);
  }
  await b.close();
}
main();
