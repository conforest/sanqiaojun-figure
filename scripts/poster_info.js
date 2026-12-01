// 海报式 · 信息版（2026-12-01）：配图节点只要有配图规格（figure-specs.json 里的 type + data），海报式就能出——
// 版式按规格的 type 直接用信息图那几种（scripts/layouts.js：flow / compare / ui / arch / mind），外面套海报的语言（styles/poster_info.css）。
// 不用再判断「这张该用什么风格」：需求写了是什么图，就出什么图，风格统一是海报式。
const { L, esc, hot } = require('./layouts'), { grain } = require('./poster_card');
function infoPoster(spec, o) {   // o: { glyph, kicker, ip }
  const d = spec.data;
  return `${o.ip || ''}<div class="x-pmeta">${esc(o.kicker || '')}</div>${o.glyph ? `<div class="x-big">${esc(o.glyph)}</div>` : ''}
    <div class="p-title">${hot(d.title)}</div>${d.sub && d.sub !== o.kicker ? `<div class="p-sub">${esc(d.sub)}</div>` : ''}${L[spec.type](d, spec.look)}${d.answer ? `<div class="p-answer">${hot(d.answer)}</div>` : ''}
    <div class="x-rules"><i></i><i></i><i></i></div>${grain}`;
}
module.exports = { infoPoster };
