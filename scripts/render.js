// 推文图出图：node render.js specs.json outDir [--theme orange]
// 视觉基因（颜色、字体）取 themes/（与课件 course-html-ppt 的 visual-core 主题保持一致）；尺寸、排版规则取 rules.py（按手机阅读倒推）。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const hot = s => esc(s).replace(/\[(.+?)\]/g, '<span class="p-hot">$1</span>');   // [文字] = 焦点词
const sv = (b, w = 22) => `<svg viewBox="0 0 24 24" width="${w}" height="${w}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${b}</svg>`;
const ICON = {
  back: sv('<path d="M15 5l-7 7 7 7"/>', 24), share: sv('<path d="M4 12v7a1 1 0 001 1h14a1 1 0 001-1v-7"/><path d="M12 3v12M7 8l5-5 5 5"/>'),
  heart: sv('<path d="M12 20s-7-4.4-9-9a5 5 0 019-3 5 5 0 019 3c-2 4.6-9 9-9 9z"/>'), star: sv('<path d="M12 3l2.8 5.8 6.2.9-4.5 4.4 1 6.2L12 17.4 6.5 20.3l1-6.2L3 9.7l6.2-.9z"/>'),
  chat: sv('<path d="M4 5h16v11H9l-5 4z"/>'), pen: sv('<path d="M4 20h4L19 9l-4-4L4 16z"/>', 16), info: sv('<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>', 14),
  signal: '<svg width="18" height="12" viewBox="0 0 18 12" fill="currentColor"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1"/><rect x="10" y="3" width="3" height="9" rx="1"/><rect x="15" y="0" width="3" height="12" rx="1"/></svg>',
  wifi: '<svg width="16" height="12" viewBox="0 0 16 12" fill="currentColor"><path d="M8 12l2.2-2.6a3.2 3.2 0 00-4.4 0zM8 4.6a7.4 7.4 0 015.2 2.1l1.4-1.6A9.6 9.6 0 008 2.4 9.6 9.6 0 001.4 5.1l1.4 1.6A7.4 7.4 0 018 4.6z"/></svg>',
  battery: '<svg width="27" height="13" viewBox="0 0 27 13" fill="none"><rect x=".5" y=".5" width="23" height="12" rx="3.5" stroke="currentColor" opacity=".4"/><rect x="2" y="2" width="18" height="9" rx="2" fill="currentColor"/><path d="M25 4.5v4" stroke="currentColor" stroke-width="1.5" opacity=".4" stroke-linecap="round"/></svg>',
};
const box = (t, f) => `<div class="p-box${f ? ' focus' : ''}"><span class="t">${esc(t)}</span></div>`;
const L = {
  // 流程图：steps[{t, exit?:{if, then}}]，focus = 第几个出口
  flow: d => `<div class="p-fig p-flow${d.steps.some(s => s.exit) ? '' : ' solo'}">${d.steps.map((s, i) => `${i ? `<div class="gap"><div class="p-down"></div><div></div><div></div></div>` : ''}<div class="r${s.end ? ' end' : ''}">${box(s.t)}${s.exit ? `<div class="link"></div><div class="exit${d.focus === i ? ' focus' : ''}"><div class="p-note">${esc(s.exit.if)}</div><b>${esc(s.exit.then)}</b></div>` : '<div></div><div></div>'}</div>`).join('')}</div>`,
  // 架构图：layers[{name, mods[]}]，focus = "层序号.模块序号"
  arch: d => `<div class="p-fig p-arch">${d.layers.map((l, i) => `${i ? (d.arrows === false ? '<div style="height:var(--sp-m)"></div>' : '<div class="p-down"></div>') : ''}<div class="layer${String(d.focus).split('.')[0] == i ? ' has-focus' : ''}"><div class="lh">${esc(l.name)}</div><div class="mods">${l.mods.map((m, j) => box(m, d.focus === `${i}.${j}`)).join('')}</div></div>`).join('')}</div>`,
  // 思维导图：root + branches[{t, leaves[]}]，focus = "分支.叶子"
  mind: d => `<div class="p-fig p-mind"><div class="root"><span>${esc(d.root)}</span></div><div class="tree">${d.branches.map((b, i) => `<div class="br"><div class="bt">${esc(b.t)}</div><div class="leaves">${b.leaves.map((x, j) => `<span class="leaf${d.focus === `${i}.${j}` ? ' focus' : ''}">${esc(x)}</span>`).join('')}</div></div>`).join('')}</div></div>`,
  // 界面图：真实 390 宽逻辑尺寸排版，整体放大到图里；crop 只截上半屏
  // 界面图：完整真实比例（390×844 逻辑像素，19.5:9），还原一个常见的内容详情页；marks 是要标注的界面元素
  ui: d => {
    const sc = d.scale || 1.62, A = d.app, I = ICON;
    const seen = new Set();  // 同一编号标在几处时，角标只出现在第一处
    const mk = (m, inner, cls = '') => { if (!m) return inner; const pin = seen.has(m) ? '' : `<b class="pin">${m}</b>`; seen.add(m); return `<span class="hl ${cls}">${inner}${pin}</span>`; };
    const marks = (A.labels || []).map(l => `<div class="lab">${mk(l.mark, `<span class="ai">${I.info}${esc(l.text)}</span>`)}</div>`).join('');
    const sbar = `<div class="sb"><span class="tm">9:41</span><span class="island"></span><span class="ic">${I.signal}${I.wifi}${I.battery}</span></div>`;
    const listPage = () => `${sbar}<div class="top nav2">${I.back}<span class="ttl">${esc(A.screen_title)}</span><span style="width:24px"></span></div>
      ${A.thumb ? '<div class="thumb"><div class="photo"><i class="sun"></i><i class="hill"></i><i class="sea"></i></div></div>' : ''}
      ${(A.groups || []).map(g => `${g.name ? `<div class="gname">${esc(g.name)}</div>` : ''}<div class="grp">${g.rows.map(x => `<div class="cell">${mk(x.mark, `<span class="lb">${esc(x.k)}</span>`)}<span class="vl">${x.toggle !== undefined ? `<i class="sw${x.toggle ? ' on' : ''}"></i>` : esc(x.v || '')}</span></div>`).join('')}</div>`).join('')}
      <div class="home"></div>`;
    const screen = A.page === 'list' ? listPage() : `
      <div class="sb"><span class="tm">9:41</span><span class="island"></span><span class="ic">${I.signal}${I.wifi}${I.battery}</span></div>
      <div class="top">${I.back}<span class="av${A.mask === false ? '' : ' mask'}"></span><span class="who"><span class="${A.mask === false ? '' : 'mask'}">${esc(A.author)}</span></span><span class="follow">关注</span>${I.share}</div>
      <div class="photo"><i class="sun"></i><i class="hill"></i><i class="sea"></i><span class="cnt">1/${A.photos || 3}</span></div>
      <div class="dots">${Array.from({ length: A.photos || 3 }, (_, i) => `<i class="${i ? '' : 'on'}"></i>`).join('')}</div>
      <div class="body"><div class="tt">${esc(A.title)}</div><div class="tx">${esc(A.text)}</div><div class="tags">${(A.tags || []).map(t => `<span>#${esc(t)}</span>`).join('')}</div>${marks}<div class="meta">${esc(A.meta || '')}</div></div>
      <div class="bar"><span class="inp">${I.pen}说点什么…</span><span class="st">${I.heart}${esc(A.stats[0])}</span><span class="st">${I.star}${esc(A.stats[1])}</span><span class="st">${I.chat}${esc(A.stats[2])}</span></div>
      <div class="home"></div>`;
    const notes = (d.notes || []).map((n, i) => `<div class="pn"><b>${i + 1}</b><span>${esc(n)}</span></div>`).join('');
    return `<div class="p-fig p-ui" style="height:${844 * sc + 40}px"><div style="width:${390 * sc}px;padding-top:20px"><div class="p-phone" style="transform:scale(${sc})"><div class="scr">${screen}</div></div></div></div><div class="p-pins">${notes}</div>`;
  },
  compare: (d, look) => {
    const rows = d.rows.map((r, i) => `<div class="row${d.focus === i ? ' focus' : ''}"><span class="k">${esc(r.k)}</span><span class="v${r.ok ? '' : ' off'}">${esc(r.v)}</span></div>`).join('');
    return look === 'card' ? `<div class="p-card">${rows}</div>` : `<div class="p-list">${rows}</div>`;
  },
};
async function main() {
  const argv = process.argv.slice(2), ti = argv.indexOf('--theme'), theme = ti >= 0 ? argv.splice(ti, 2)[1] : 'orange';
  const [specFile, outDir] = argv; let specs = JSON.parse(fs.readFileSync(specFile, 'utf8'));
  // 也能直接吃 image-skill 的 images.json：{images:[{id,type,data,status}]}
  if (specs.images) specs = specs.images.filter(i => i.data && i.mode === 'auto').map(i => ({ id: i.id, type: i.type, data: i.data, surface: i.surface, look: i.look }));
  const sizes = execFileSync('python3', [path.join(HERE, 'rules.py')]).toString(), css = fs.readFileSync(path.join(ROOT, 'styles', 'post.css'), 'utf8');
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1080, height: 600 }, deviceScaleFactor: 2 });
  for (const s of specs) {
    const surface = s.surface || 'ink';
    const colors = execFileSync('python3', [path.join(HERE, 'tokens_css.py'), theme, surface]).toString() + execFileSync('python3', [path.join(HERE, 'tokens_css.py'), theme, 'paper']).toString().replace(':root', '.p-phone .scr');
    const d = s.data;
    const body = `<div class="p-title">${hot(d.title)}</div>${d.sub ? `<div class="p-sub">${esc(d.sub)}</div>` : ''}${L[s.type](d, s.look)}${d.answer ? `<div class="p-answer">${hot(d.answer)}</div>` : ''}<div class="p-sign"><b>三桥君</b><span>${esc(d.sign || 'AI 落地记录')}</span></div>`;
    const html = `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css}</style></head><body class="${surface}">${body}</body></html>`;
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
    const f = path.join(outDir, s.id + '.png');
    const h = await p.evaluate(() => Math.ceil(document.body.getBoundingClientRect().height));
    await p.screenshot({ path: f, clip: { x: 0, y: 0, width: 1080, height: h }, fullPage: true });
    console.log(`${s.id} → ${f}  (1080×${h})`);
  }
  await b.close();
}
main();
