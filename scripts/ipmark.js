// IP 水印 · 背景大字：出图入口共用。配置在场景模板的 ip_mark：
//   {"text": "三桥君", "latin": false, "vertical": false, "size_w": 0.36, "at": {"left": 0.08, "bottom": -0.18}, "opacity": 0.05, "check": {"op_max": 0.08, "op_min": 0.03, "shown_min": 0.5}}
// at 的单位：left/right 按画布宽的比例，top/bottom 按字号的倍数（负数 = 出血裁掉）。
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
// tone：'light' | 'dark'。暗底上同样的透明度更显眼，所以 opacity 可以按明暗分开写
function html(M, W, tone = 'light') {
  if (!M) return '';
  const op = typeof M.opacity === 'object' ? M.opacity[tone] : M.opacity;
  const fs = Math.round(M.size_w * W), at = M.at || {};
  const pos = ['left', 'right'].filter(k => at[k] !== undefined).map(k => `${k}:${Math.round(at[k] * W)}px`)
    .concat(['top', 'bottom'].filter(k => at[k] !== undefined).map(k => `${k}:${Math.round(at[k] * fs)}px`)).join(';');
  return `<div class="ip-ghost${M.latin ? ' latin' : ''}${M.vertical ? ' v' : ''}" style="--ip-fs:${fs}px;--ip-op:${op};${pos}">${esc(M.text)}</div>`;
}
// 自检：第一眼看不出（透明度在 op_min 和 op_max 之间），细看认得出（字在画布里露出的面积 ≥ shown_min）
async function check(p, M, label) {
  if (!M) return [];
  const C = M.check || {}, r = await p.evaluate(() => {
    const g = document.querySelector('.ip-ghost'); if (!g) return null;
    const b = g.getBoundingClientRect(), W = innerWidth, H = document.body.getBoundingClientRect().height || innerHeight;
    const iw = Math.max(0, Math.min(b.right, W) - Math.max(b.left, 0)), ih = Math.max(0, Math.min(b.bottom, H) - Math.max(b.top, 0));
    return { op: +getComputedStyle(g).opacity, shown: b.width * b.height ? iw * ih / (b.width * b.height) : 0 };
  });
  if (!r) return [`${label} 没有 IP 水印`];
  const e = [];
  if (C.op_max && r.op > C.op_max) e.push(`${label} IP 水印太显眼（透明度 ${r.op}，最多 ${C.op_max}）`);
  if (C.op_min && r.op < C.op_min) e.push(`${label} IP 水印淡到看不见（透明度 ${r.op}，至少 ${C.op_min}）`);
  if (C.shown_min && r.shown < C.shown_min) e.push(`${label} IP 水印裁掉太多，只露出 ${Math.round(r.shown * 100)}%，至少 ${C.shown_min * 100}%`);
  return e;
}
// 主题的明暗：配色库主题写在 palette.tone；不在库里的按 light
const toneOf = (root, theme) => { try { return JSON.parse(require('fs').readFileSync(require('path').join(root, 'themes', theme + '.json'), 'utf8')).palette?.tone || 'light'; } catch { return 'light'; } };
module.exports = { html, check, toneOf };
