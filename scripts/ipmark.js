// IP 水印 · 背景大字（2026-11-30）：出图入口共用。本人：「注意力不在水印上，第一眼看不到；要溯源时知道是我们做的」。
// 1. 画面上：IP 名是版面里最大、最淡的一层，压在所有内容后面、出血裁掉一部分。摆法有好几种（竖排拼音、倒置、斜放、镜面；中文不正放），
//    写在场景模板 ip_mark.variants；一组图按顺序轮换，相邻不重复，看起来是设计的一部分，不是同一个戳反复盖。
// 2. 文件里：每张 PNG 写入作者信息（scripts/png_meta.py），画面上看不见，要溯源时一查就有。
// variant 字段：text、latin、vertical、rotate（度）、mirror（左右镜像）、size_w（字号 = 画布宽 × 它）、
//   at：left/right 按画布宽的比例，top/bottom 按字号的倍数（负数 = 出血裁掉）。
const fs = require('fs'), path = require('path');
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const variants = M => M.variants || [M];
// tone：'light' | 'dark'。暗底上同样的透明度更显眼，所以 opacity 可以按明暗分开写。n：这张图在这一组里的序号，决定用哪种摆法
function html(M, W, tone = 'light', n = 0) {
  if (!M) return '';
  const V = variants(M), v = { ...M, ...V[n % V.length] }, op = typeof v.opacity === 'object' ? v.opacity[tone] : v.opacity;
  const fs_ = Math.round(v.size_w * W), at = v.at || {};
  const pos = ['left', 'right'].filter(k => at[k] !== undefined).map(k => `${k}:${Math.round(at[k] * W)}px`)
    .concat(['top', 'bottom'].filter(k => at[k] !== undefined).map(k => `${k}:${Math.round(at[k] * fs_)}px`)).join(';');
  const tf = [v.rotate ? `rotate(${v.rotate}deg)` : '', v.mirror ? 'scaleX(-1)' : ''].filter(Boolean).join(' ');
  return `<div class="ip-ghost${v.latin ? ' latin' : ''}${v.vertical ? ' v' : ''}" data-variant="${esc(v.name || n % V.length)}" style="--ip-fs:${fs_}px;--ip-op:${op};${pos}${tf ? `;transform:${tf}` : ''}">${esc(v.text)}</div>`;
}
// 自检：第一眼看不出（透明度在 op_min 和 op_max 之间），细看认得出（字在画布里露出的面积 ≥ shown_min）
async function check(p, M, label) {
  if (!M) return [];
  const C = M.check || {}, r = await p.evaluate(() => {
    const g = document.querySelector('.ip-ghost'); if (!g) return null;
    const b = g.getBoundingClientRect(), W = innerWidth, H = document.body.getBoundingClientRect().height || innerHeight;
    const iw = Math.max(0, Math.min(b.right, W) - Math.max(b.left, 0)), ih = Math.max(0, Math.min(b.bottom, H) - Math.max(b.top, 0));
    return { op: +getComputedStyle(g).opacity, shown: b.width * b.height ? iw * ih / (b.width * b.height) : 0, v: g.dataset.variant };
  });
  if (!r) return [`${label} 没有 IP 水印`];
  const e = [];
  const v = variants(M).find(x => (x.name || '') === r.v) || {};   // 本人 2026-12-02：中文正放第一眼会被读出来、抢海报本身；只许倒置、镜像、斜放
  if (/[\u4e00-\u9fff]/.test(v.text || '') && !v.mirror && !(v.rotate && v.rotate % 360)) e.push(`${label} IP 水印中文正放（${r.v}），会被一眼读出来；改成倒置、镜像或斜放`);
  if (C.op_max && r.op > C.op_max) e.push(`${label} IP 水印太显眼（透明度 ${r.op}，最多 ${C.op_max}）`);
  if (C.op_min && r.op < C.op_min) e.push(`${label} IP 水印淡到看不见（透明度 ${r.op}，至少 ${C.op_min}）`);
  if (C.shown_min && r.shown < C.shown_min) e.push(`${label} IP 水印（${r.v}）裁掉太多，只露出 ${Math.round(r.shown * 100)}%，至少 ${C.shown_min * 100}%`);
  if (C.shown_max && r.shown > C.shown_max) e.push(`${label} IP 水印（${r.v}）整个露在画面里（${Math.round(r.shown * 100)}%），要出血裁掉一部分，才像版面的一部分`);
  return e;
}
// 主题的明暗：配色库主题写在 palette.tone；不在库里的按 light
const toneOf = (root, theme) => { try { return JSON.parse(fs.readFileSync(path.join(root, 'themes', theme + '.json'), 'utf8')).palette?.tone || 'light'; } catch { return 'light'; } };
// 溯源：给出好的 PNG 写入作者信息（看不见）
const stamp = (file, M, extra = {}) => M?.meta && require('child_process').execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), [path.join(__dirname, 'png_meta.py'), 'write', file, JSON.stringify({ ...M.meta, ...extra })]);
module.exports = { html, check, toneOf, stamp };
