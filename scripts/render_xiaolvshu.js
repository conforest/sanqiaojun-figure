// 小绿书（公众号图片消息）：node scripts/render_xiaolvshu.js xiaolvshu-need.json outDir [--theme riso]（不写就用需求单的 theme，再不写按选题推荐）
// 场景模板 templates/xiaolvshu.json 定画布、显示大小、字号和版式；颜色只来自 themes/*.json；图的版式和推文配图共用 scripts/layouts.js。
// 输入是小绿书需求单（一张卡一个判断，图从配图链取，文案从认知链压缩）。产出：X1.png…（3:4 卡片）、xiaolvshu.json（标题、正文、图片顺序）、preview.png（手机上滑着看的样子）。
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process'), { chromium } = require('playwright');
const { R, card, esc } = require('./card_recipes'), { visibility, judge } = require('./poster');
const HERE = __dirname, ROOT = path.join(HERE, '..');
const opt = (a, k, d) => { const i = a.indexOf(k); return i >= 0 ? a.splice(i, 2)[1] : d; };
const norm = s => String(s).replace(/[\s“”"「」『』·]/g, '');
const py = (...a) => execFileSync('python3', a).toString();
const grain = `<svg class="grain" width="100%" height="100%"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2"/><feColorMatrix type="saturate" values="0"/></filter><rect width="100%" height="100%" filter="url(#n)" opacity=".25"/></svg>`;

// 需求自检：张数、首图、每个认知节点都落在卡上、配图节点存在、文案字数和叫法
function checkNeed(N, T, base) {
  const e = [], P = N.pages, rd = f => JSON.parse(fs.readFileSync(path.join(base, f), 'utf8'));
  if (P.length < T.pages.min || P.length > T.pages.max) e.push(`卡片 ${P.length} 张，应 ${T.pages.min} 到 ${T.pages.max} 张`);
  if (P[0]?.role !== 'cover') e.push('第一张要是首图（role: cover）');
  const chain = rd(N.source.chain), fc = rd(N.source.figure_chain), fids = new Set(fc.nodes.map(n => n.fid));
  const covered = new Set(P.flatMap(p => p.covers || []));
  for (const n of chain.nodes) if (!covered.has(n.id)) e.push(`认知节点 ${n.id}「${n.new_step}」没有落在任何一张卡上`);
  for (const p of P) {
    for (const c of p.covers || []) if (!chain.nodes.some(n => n.id === c)) e.push(`${p.id} covers 里的 ${c} 不在认知链里`);
    if (p.fid && !fids.has(p.fid)) e.push(`${p.id} 的配图节点 ${p.fid} 不在配图链里`);
    if (p.role !== 'cover' && !p.fid) e.push(`${p.id} 没写取自哪个配图节点（fid）`);
  }
  const rs = P.filter(p => p.role !== 'cover').map(p => p.recipe);
  rs.forEach((r, i) => { if (!R[r]) e.push(`${P[i + 1].id} 的版式 ${r} 不存在`); else if (i && r === rs[i - 1] && r !== 'poster') e.push(`${P[i + 1].id} 和上一张都是 ${r}，同一种版式不连着用`); });
  // 版式变化：信息版式按 recipe 算；海报式内页按「大字 + 主体」算，同一组里大字和主体都不重复
  const key = p => p.recipe === 'poster' ? 'poster:' + (p.data?.glyphs?.[0]?.ch || '') : p.recipe;
  const inner = P.filter(p => p.role !== 'cover'), kinds = new Set(inner.map(key)).size, need = Math.min(6, inner.length);
  if (kinds < need) e.push(`内页只用了 ${kinds} 种版式，至少 ${need} 种`);
  const seen = {};
  for (const p of inner.filter(p => p.recipe === 'poster')) for (const k of [...(p.data?.glyphs || []).map(g => '大字「' + g.ch + '」'), ...(p.data?.subjects || []).map(s => '主体 ' + s.image)]) { if (seen[k]) e.push(`${p.id} 和 ${seen[k]} 用了同一个${k}`); else seen[k] = p.id; }
  const C = N.copy, len = s => [...String(s).replace(/\s/g, '')].length;
  if (len(C.title) > T.copy.title_max) e.push(`标题 ${len(C.title)} 字，超过 ${T.copy.title_max}`);
  if (len(C.text) > T.copy.text_max) e.push(`正文 ${len(C.text)} 字，超过 ${T.copy.text_max}`);
  const warn = len(C.text) < T.copy.text_aim[0] || len(C.text) > T.copy.text_aim[1] ? [`正文 ${len(C.text)} 字，建议 ${T.copy.text_aim.join(' 到 ')} 字`] : [];
  if (N.source.text) {
    const art = norm(fs.readFileSync(path.join(base, N.source.text), 'utf8'));
    for (const t of C.terms || []) { if (!art.includes(norm(t))) e.push(`文案用词「${t}」正文里没有，叫法要和正文一致`); if (!norm(C.text).includes(norm(t))) e.push(`terms 里的「${t}」文案里没用到`); }
  }
  return { errs: e, warn };
}

// 首图：图文穿插海报。两个字上下错开（左上、右下），主体从顶上吊下来，夹在两字之间；焦点字压回主体前面
function cover(page, T, base) {
  const P = page.form.styles.poster, G = T.layout.poster, chars = [...P.display], u = v => `calc(var(--u) * ${v})`;
  const at = i => i === 0 ? `left:${u(G.first.left)};top:${u(G.first.top)}` : `right:${u(G.last.right)};top:${u(G.last.top)}`;
  const glyphs = cls => `<div class="gl ${cls}" style="font-size:${u(G.glyph_u)}">${chars.map((ch, i) => `<span class="${ch === P.front ? 'hot' + (cls === 'front' ? ' focus' : '') : ''}" style="${at(i)}">${esc(ch)}</span>`).join('')}</div>`;
  // 主体：按灯罩下沿定位；主体顶不在画布顶时，把 SVG 的吊线往上接长（改 viewBox，不另画线）
  const S = G.subject, svg = fs.readFileSync(path.join(base, P.subject.image), 'utf8'), [, , vw, vh] = svg.match(/viewBox="([\d.\s-]+)"/)[1].split(/\s+/).map(Number);
  const unit = S.height / vh, top = S.rim - S.rim_at * S.height, ext = Math.max(0, top / unit);
  const longer = ext ? svg.replace(/viewBox="[^"]+"/, `viewBox="0 ${-ext} ${vw} ${vh + ext}"`).replace(/(<rect[^>]*?)y="0"([^>]*?)height="(\d+)"/, (m, a, b, h) => `${a}y="${-ext}"${b}height="${+h + ext}"`) : svg;
  const src = 'data:image/svg+xml;base64,' + Buffer.from(longer).toString('base64');
  const subj = `<img class="subj" src="${src}" style="left:${S.cx_pct}%;top:${u(top - ext * unit)};height:${u(S.height + ext * unit)}">`;
  const cy = S.rim - G.ring.d * .3;
  const deco = `<i class="ring" style="left:calc(${S.cx_pct}% - ${u(G.ring.d / 2)});top:${u(cy - G.ring.d / 2)};width:${u(G.ring.d)};height:${u(G.ring.d)}"></i>`
    + `<i class="dot" style="right:${u(6)};top:${u(G.first.top + 2)}"></i>`
    + `<div class="rules" style="right:0;top:${u(G.first.top + 8)}">${`<i style="width:${u(9)}"></i>`.repeat(3)}</div>`;
  const parts = P.subline.split(/[，,]/), sub = `<div class="x-sub" style="left:${u(G.subline.left)};bottom:${u(G.subline.bottom)}">${parts.map((s, i) => esc(s) + (i < parts.length - 1 ? '<b>·</b>' : '')).join('<br>')}</div>`;
  return `<div class="c-wrap">${deco}${glyphs('back')}${subj}${glyphs('front')}${sub}${grain}</div>`;
}

// 海报式内页（recipe: poster）：和首图同一套语言——巨型字、一个去色主体、穿插、细线、颗粒。位置都写在需求单里（单位 u = 卡片高 / 100）
function posterCard(page, i, total, ip, base) {
  const d = page.data, u = v => `calc(var(--u) * ${v})`, pos = o => ['left', 'right', 'top', 'bottom'].filter(k => o[k] !== undefined).map(k => `${k}:${u(o[k])}`).join(';');
  const img = f => 'data:image/svg+xml;base64,' + fs.readFileSync(path.join(base, f)).toString('base64');
  let fset = false; const fx = () => (fset ? '' : (fset = true, ' focus'));
  const glyphs = layer => `<div class="gl ${layer}">${d.glyphs.map(g => `<span class="${g.hot ? 'hot' : ''}${g.hot && (layer === 'front') === !!g.front && g.focus ? fx() : ''}${layer === 'front' && !g.front ? ' off' : ''}" style="${pos(g)};font-size:${u(g.size)};letter-spacing:${g.track || 0}em${layer === 'front' && g.clip ? `;clip-path:inset(${g.clip.map(v => v + '%').join(' ')})` : ''}">${esc(g.ch)}</span>`).join('')}</div>`;   // clip：前面一层只露出这个字的一部分（上 右 下 左，百分比）
  const subj = s => `<img class="subj" src="${img(s.image)}" style="${pos(s)};width:${u(s.w)};height:auto;transform:rotate(${s.rotate || 0}deg)">`;
  const tag = t => `<span class="x-tag${t.ghost ? ' ghost' : ''}${t.focus ? fx() : ''}" style="${pos(t)};transform:rotate(${t.rotate || 0}deg)">${esc(t.text)}</span>`;
  const C = d.caption, cap = `<div class="x-cap" style="${pos(C)};width:${u(C.w)}"><b>${esc(C.title).replace(/\n/g, '<br>')}</b>${(C.lines || []).map(l => `<p>${esc(l)}</p>`).join('')}</div>`;
  const deco = (d.deco || []).map(x => x.ring ? `<i class="ring" style="${pos(x)};width:${u(x.ring)};height:${u(x.ring)}"></i>` : `<div class="rules" style="${pos(x)}">${`<i style="width:${u(x.rules)}"></i>`.repeat(3)}</div>`).join('');
  return `<div class="c-wrap">${deco}${glyphs('back')}${(d.subjects || []).map(subj).join('')}${glyphs('front')}${(d.tags || []).map(tag).join('')}${cap}${grain}
    <div class="x-pmeta">${String(i + 1).padStart(2, '0')} / ${String(total).padStart(2, '0')}${page.kicker ? ` · ${esc(page.kicker)}` : ''}</div>${ip ? `<div class="x-ip">${esc(ip)}</div>` : ''}</div>`;
}

async function main() {
  const a = process.argv.slice(2), cli = opt(a, '--theme', null);
  const [needFile, outDir] = a, base = path.dirname(path.resolve(needFile)), N = JSON.parse(fs.readFileSync(needFile, 'utf8'));
  // 配色：命令行 --theme 优先，其次需求单 theme.name，都没写就按选题从配色库里推荐一套（scripts/palette.py）
  const pick = JSON.parse(py(path.join(HERE, 'palette.py'), 'pick', cli || N.theme?.name || '', N.copy.title + '\n' + N.copy.text));
  const theme = pick.name; console.log(`配色：${theme}（${cli ? '命令行指定' : N.theme?.name ? '需求单指定：' + (N.theme.why || '没写理由') : '按选题推荐：' + pick.why}）`);
  const palErrs = JSON.parse(py(path.join(HERE, 'palette.py'), 'check', theme));
  const T = JSON.parse(fs.readFileSync(path.join(ROOT, 'templates', 'xiaolvshu.json'), 'utf8')), C = T.canvas.card;
  const { errs, warn } = checkNeed(N, T, base); errs.push(...palErrs);
  if (N.theme?.name && !cli && !N.theme.why) warn.push('需求单的 theme 没写为什么选这套配色（theme.why）');
  const sizes = py(path.join(HERE, 'scene.py'), 'xiaolvshu', 'card'), minPx = +sizes.match(/--min-px:(\d+)px/)[1];
  const colors = py(path.join(HERE, 'tokens_css.py'), theme, T.surface);
  const css = f => fs.readFileSync(path.join(ROOT, 'styles', f), 'utf8');
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch(), files = [];
  const htmlOf = pg => pg.recipe === 'poster'
    ? `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css('cover.css')}${css('xiaolvshu.css')}</style></head><body class="c-poster x-cover x-pcard">${posterCard(pg, N.pages.indexOf(pg), N.pages.length, T.ip_mark?.text, base)}</body></html>`
    : pg.role === 'cover'
    ? `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css('cover.css')}${css('xiaolvshu.css')}</style></head><body class="c-poster x-cover">${cover(pg, T, base)}</body></html>`
    : `<html><head><meta charset="utf-8"><style>${colors}${sizes}${css('xiaolvshu.css')}</style></head><body class="${T.surface} x-card">${card(pg, N.pages.indexOf(pg), N.pages.length, T.ip_mark?.text)}</body></html>`;
  for (const pg of N.pages) {
    const p = await b.newPage({ viewport: { width: C.w, height: C.h }, deviceScaleFactor: T.dpr }), isCover = pg.role === 'cover';
    const html = htmlOf(pg);
    await p.setContent(html); await p.evaluate(() => document.fonts.ready);
    const qa = await p.evaluate(({ minPx, exempt, gapMax, coverMin }) => {
      const W = innerWidth, H = innerHeight, skip = e => e.closest('.grain') || exempt.some(x => e.closest(x));
      const all = [...document.querySelectorAll('body *')];
      const texty = e => [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      const small = all.filter(e => !skip(e) && texty(e) && parseFloat(getComputedStyle(e).fontSize) < minPx - .5).map(e => e.textContent.trim().slice(0, 12));
      const cov = document.body.classList.contains('c-poster');
      const out = cov ? [] : all.filter(e => { const r = e.getBoundingClientRect(); return r.width && (r.left < -1 || r.top < -1 || r.right > W + 1 || r.bottom > H + 1); }).map(e => e.className || e.textContent.trim().slice(0, 8));
      // 撑满检查：把有字的元素、细线、色块的竖向范围并起来，看总覆盖和最大空白段
      let gap = 0, span = 0;
      if (!cov) {
        const segs = all.filter(e => !e.closest('.x-ip')).flatMap(e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e); if (!r.height) return [];
          const line = parseFloat(cs.borderTopWidth) || parseFloat(cs.borderBottomWidth) || parseFloat(cs.borderLeftWidth); if (texty(e)) { const g = document.createRange(); g.selectNodeContents(e); const b = g.getBoundingClientRect(); return [[b.top, b.bottom]]; } return line ? [[r.top, r.bottom]] : []; }).sort((a, b) => a[0] - b[0]);
        let end = segs.length ? segs[0][0] : 0; const top = end;
        for (const [a, b] of segs) { if (a > end) gap = Math.max(gap, a - end); end = Math.max(end, b); }
        span = (end - top) / H; gap /= H;
      }
      const body = document.querySelector('.x-body'), over = body ? Math.max(0, body.scrollHeight - body.clientHeight) : 0;
      const focus = document.querySelectorAll('.focus,.x-hot').length;
      return { small, out, focus, gap, span, over };
    }, { minPx, exempt: T.min_exempt || [], gapMax: T.density.gap_max, coverMin: T.density.cover_min });
    if (qa.over > 1) errs.push(`${pg.id} 版式内容超出 ${qa.over}px，压进了收尾句：删字、换版式或拆卡`);
    const isPoster = pg.recipe === 'poster';
    if (!isCover && !isPoster && qa.span < T.density.cover_min) errs.push(`${pg.id} 内容只撑到画布高的 ${Math.round(qa.span * 100)}%，至少 ${T.density.cover_min * 100}%：加内容或换版式`);
    if (!isCover && !isPoster && qa.gap > T.density.gap_max) errs.push(`${pg.id} 有一段 ${Math.round(qa.gap * 100)}% 画布高的空白，最多 ${T.density.gap_max * 100}%`);
    if (qa.small.length) errs.push(`${pg.id} 字太小（手机上 < ${T.min_pt}pt）：${qa.small.join(' / ')}`);
    if (qa.out.length) errs.push(`${pg.id} 有东西出了卡片：${[...new Set(qa.out)].join(' ')}`);
    if (qa.focus !== 1) errs.push(`${pg.id} 焦点（橙色）应只有 1 处，现在 ${qa.focus} 处`);
    if (isPoster) {
      const vis = await visibility(p); errs.push(...judge(vis, T.poster_check, pg.id, false));
      console.log(`  ${pg.id} 穿插：大字露出 ${vis.glyphs.map(r => Math.round(r * 100) + '%').join(' / ')}，主体露出 ${Math.round(vis.subject * 100)}%`);
    }
    if (isCover) {
      const vis = await visibility(p); errs.push(...judge(vis, T.poster_check, pg.id, true));
      console.log(`  穿插：大字露出 ${vis.glyphs.map(r => Math.round(r * 100) + '%').join(' / ')}，主体露出 ${Math.round(vis.subject * 100)}%`);
      // 缩略图检查：首图在信息流里约 thumb.view_pt 宽，副题要还能读
      const k = T.canvas.thumb.view_pt / C.w, fs_ = await p.evaluate(() => parseFloat(getComputedStyle(document.querySelector('.x-sub')).fontSize));
      if (fs_ * k < T.thumb_min_pt) errs.push(`${pg.id} 缩略图里副题只有 ${(fs_ * k).toFixed(1)}pt，至少 ${T.thumb_min_pt}pt`);
    }
    const f = path.join(outDir, pg.id + '.png'); await p.screenshot({ path: f }); await p.close(); files.push(f);
    console.log(`${pg.id} → ${f}  (${C.w * T.dpr}×${C.h * T.dpr})`);
  }
  fs.writeFileSync(path.join(outDir, 'xiaolvshu.json'), JSON.stringify({ template: T.version, theme, title: N.copy.title, text: N.copy.text, images: files.map(f => path.basename(f)) }, null, 1));
  // 预览：左边是首图在信息流里的样子，右边是滑着看的全部卡片（按手机上的真实大小缩放）
  const img = f => 'data:image/png;base64,' + fs.readFileSync(f).toString('base64');
  const paper = py(path.join(HERE, 'tokens_css.py'), theme, 'paper'), cw = 188, ch = cw * C.h / C.w;
  const P = await b.newPage({ viewport: { width: 1400, height: 800 }, deviceScaleFactor: 2 });
  await P.setContent(`<html><head><meta charset="utf-8"><style>${paper}*{box-sizing:border-box;margin:0}body{background:var(--m-chipbg);font-family:var(--font-zh);color:var(--m-text);padding:24px;display:flex;gap:36px;align-items:flex-start;width:1400px}
    .cap{font-size:13px;color:var(--m-sub);margin:0 0 8px}.feed{width:${T.canvas.thumb.view_pt}px;background:var(--m-fill);border-radius:10px;overflow:hidden;box-shadow:var(--m-shadow)}.feed img{width:100%;display:block}.feed .t{font-size:14px;font-weight:700;padding:8px 10px 10px;line-height:1.4}
    .grid{display:grid;grid-template-columns:repeat(5,${cw}px);gap:14px}.grid div{position:relative}.grid img{width:${cw}px;height:${ch}px;display:block;border-radius:6px;box-shadow:var(--m-shadow)}.grid b{position:absolute;left:6px;top:6px;font-size:11px;background:var(--m-text);color:var(--page);border-radius:8px;padding:1px 7px}</style></head>
    <body><div><div class="cap">首图在信息流里（约 ${T.canvas.thumb.view_pt}pt 宽）</div><div class="feed"><img src="${img(files[0])}"><div class="t">${esc(N.copy.title)}</div></div></div>
    <div><div class="cap">滑着看的 ${files.length} 张（每张 ${C.w}×${C.h}）</div><div class="grid">${files.map((f, i) => `<div><img src="${img(f)}"><b>${i + 1}</b></div>`).join('')}</div></div></body></html>`);
  const h = await P.evaluate(() => Math.ceil(document.body.scrollHeight)) ;
  await P.screenshot({ path: path.join(outDir, 'preview.png'), clip: { x: 0, y: 0, width: 1400, height: h } });
  await b.close();
  warn.forEach(w => console.log('! ' + w));
  errs.forEach(e => console.log('✗ ' + e));
  console.log(errs.length ? `小绿书自检 ${errs.length} 项不过` : '小绿书自检通过');
  if (errs.length) process.exitCode = 1;
}
main();
