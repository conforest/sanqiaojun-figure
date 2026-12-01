// 海报式作图效果（2026-11-30）：巨型字、一个去色主体、穿插、细线、颗粒，强调色只给一处。
// 小绿书内页（recipe: poster）和任何配图节点（作图效果「海报式」，见 catalog/effects.yaml）共用这一份。位置单位 u = 画布高 / 100。
const fs = require('fs'), path = require('path');
const { esc } = require('./card_recipes');
const grain = `<svg class="grain" width="100%" height="100%"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2"/><feColorMatrix type="saturate" values="0"/></filter><rect width="100%" height="100%" filter="url(#n)" opacity=".25"/></svg>`;

// 海报式内页（recipe: poster）：和首图同一套语言——巨型字、一个去色主体、穿插、细线、颗粒。位置都写在需求单里（单位 u = 卡片高 / 100）
// ip：IP 水印的 HTML（scripts/ipmark.js 出，背景大字，放在最底层）。meta：小绿书写「页码 / 总数 · 眉题」；配图节点没有页码，只写眉题（total 传 0）
function posterCard(page, i, total, ip, base) {
  const d = page.data, u = v => `calc(var(--u) * ${v})`, pos = o => ['left', 'right', 'top', 'bottom'].filter(k => o[k] !== undefined).map(k => `${k}:${u(o[k])}`).join(';');
  const img = f => 'data:image/svg+xml;base64,' + fs.readFileSync(path.resolve(base, f)).toString('base64');
  let fset = false; const fx = () => (fset ? '' : (fset = true, ' focus'));
  const glyphs = layer => `<div class="gl ${layer}">${d.glyphs.map(g => `<span class="${g.whole ? 'whole ' : ''}${g.hot ? 'hot' : ''}${g.hot && (layer === 'front') === !!g.front && g.focus ? fx() : ''}${layer === 'front' && !g.front ? ' off' : ''}" style="${pos(g)};font-size:${u(g.size)};letter-spacing:${g.track || 0}em${layer === 'front' && g.clip ? `;clip-path:inset(${g.clip.map(v => v + '%').join(' ')})` : ''}">${esc(g.ch)}</span>`).join('')}</div>`;   // clip：前面一层只露出这个字的一部分（上 右 下 左，百分比）
  const subj = s => `<img class="subj" src="${img(s.abs ? path.join(__dirname, '..', s.image) : s.image)}" style="${pos(s)};width:${u(s.w)};height:auto;transform:rotate(${s.rotate || 0}deg)">`;
  const tag = t => `<span class="x-tag${t.ghost ? ' ghost' : ''}${t.note ? ' note' : ''}${t.focus ? fx() : ''}" style="${pos(t)};transform:rotate(${t.rotate || 0}deg)">${esc(t.text)}</span>`;
  const C = d.caption, cap = `<div class="x-cap" style="${pos(C)};width:${u(C.w)}"><b>${esc(C.title).replace(/\n/g, '<br>')}</b>${(C.lines || []).map(l => `<p>${esc(l)}</p>`).join('')}</div>`;
  const deco = (d.deco || []).map(x => x.ring ? `<i class="ring" style="${pos(x)};width:${u(x.ring)};height:${u(x.ring)}"></i>` : `<div class="rules" style="${pos(x)}">${`<i style="width:${u(x.rules)}"></i>`.repeat(3)}</div>`).join('');
  // blocks：用 HTML 画的主角（手机界面、叠着的纸），和实物一样按位置放
  const block = k => `<div class="x-block ${k.cls || ''}" style="${pos(k)};width:${u(k.w)}${k.h ? `;height:${u(k.h)}` : ''};transform:rotate(${k.rotate || 0}deg)">${k.html}</div>`;
  return `<div class="c-wrap">${ip || ''}${deco}${glyphs('back')}${(d.subjects || []).map(subj).join('')}${(d.blocks || []).map(block).join('')}${glyphs('front')}${(d.tags || []).map(tag).join('')}${cap}${grain}
    ${total || page.kicker ? `<div class="x-pmeta">${total ? `${String(i + 1).padStart(2, '0')} / ${String(total).padStart(2, '0')}${page.kicker ? ' · ' : ''}` : ''}${page.kicker ? esc(page.kicker) : ''}</div>` : ''}</div>`;   // 没有眉题就不画
}

module.exports = { posterCard, grain };
