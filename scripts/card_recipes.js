// 小绿书内页的版式（recipe）。一张卡 = 眉题行 / 标题 / 一种版式 / 收尾句；没有页脚署名，IP 只在右边距留一道很淡的竖排拼音。
// 规则（docs/xiaolvshu.md 三）：越大越细；只用细线和直角模块，不用圆角卡片、阴影、渐变；橙色只给一个焦点；内容撑满画布，不靠上下留空居中。
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const hot = s => esc(s).replace(/\[(.+?)\]/g, '<b class="x-hot">$1</b>');     // [文字] = 焦点（这张卡版式里没有焦点时才用）
const br = s => hot(s).replace(/\n/g, '<br>');
const n2 = i => String(i + 1).padStart(2, '0');
const F = x => x ? ' focus' : '';

const R = {
  poster: () => '',   // 海报式内页由 render_xiaolvshu.js 的 posterCard 出（要读主体图），这里只登记名字
  // 原文 + 一个大数字：法规原话一段，最硬的那个数字放大成焦点
  statement: d => `<div class="x-mega focus"><span class="v">${esc(d.mega.value)}</span><span class="l">${br(d.mega.label)}</span></div>
    <div class="x-quote">${d.quote.map(q => `<p>${br(q)}</p>`).join('')}<p class="x-from">${br(d.from)}</p></div>`,
  // 分层：每层一行，左边是在哪、能不能关，右边是这一层装着什么
  layers: d => d.layers.map(l => `<div class="x-layer${F(l.focus)}"><div class="w"><b>${esc(l.where)}</b><span class="st">${esc(l.state)}</span></div><ul>${l.what.map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>`).join(''),
  // 高行账本：编号 / 做了什么 / 结果
  ledger: d => d.rows.map((r, i) => `<div class="x-row${F(r.focus)}"><span class="n">${n2(i)}</span><span class="k">${esc(r.k)}</span><span class="v">${esc(r.v)}</span></div>`).join(''),
  // 四格：四种「别人」各自的结果
  matrix: d => `<div class="x-matrix">${d.cells.map(c => `<div class="c${F(c.focus)}"><span class="k">${esc(c.who)}</span><span class="v">${br(c.v)}</span></div>`).join('')}</div>`,
  // 竖排流程：编号 + 一步 + 一句说明
  pipeline: d => d.steps.map((s, i) => `<div class="x-step${F(s.focus)}"><span class="n">${n2(i)}</span><div><b>${esc(s.t)}</b>${s.d ? `<p>${esc(s.d)}</p>` : ''}</div></div>`).join(''),
  // 上下两块：两种情况各一块，焦点那块是要做的事
  split: d => d.blocks.map(b => `<div class="x-block${F(b.focus)}"><span class="k">${esc(b.label)}</span><p>${esc(b.scene)}</p><span class="v">${esc(b.v)}</span></div>`).join(''),
  // 剩下的那个：几样东西排开，丢了的划掉，唯一留下的是焦点
  survivor: d => d.items.map(x => `<div class="x-surv${x.alive ? ' alive focus' : ''}"><span class="k">${esc(x.k)}</span><span class="v">${esc(x.v)}</span></div>`).join(''),
  // 收尾清单：问一句、答一句
  checklist: d => d.items.map((x, i) => `<div class="x-check${F(x.focus)}"><span class="n">${n2(i)}</span><div><b>${esc(x.q)}</b><p>${esc(x.a)}</p></div></div>`).join(''),
};

function card(page, i, total, ip) {
  const d = page.data;
  return `<div class="x-meta"><span>${esc(page.kicker || '')}</span><span>${n2(i)} / ${String(total).padStart(2, '0')}</span></div>
  <h1 class="x-xl">${br(d.title)}</h1>${d.sub ? `<p class="x-sub">${esc(d.sub)}</p>` : ''}
  <div class="x-body r-${page.recipe}">${R[page.recipe](d)}</div>
  ${d.end ? `<p class="x-end">${br(d.end)}</p>` : ''}
  ${ip ? `<div class="x-ip">${esc(ip)}</div>` : ''}`;
}
module.exports = { R, card, esc };
