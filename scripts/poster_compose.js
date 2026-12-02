// 海报式 · 按作图需求（brief）排版（2026-12-01）。不是套模板，是把海报的底层逻辑写成排法：
// 1 一张图只讲一句话（brief.line，压在底部）；2 一个主角占画面上面六成（hero），大小悬殊；3 主角出血、略斜、和别的元素穿插；
// 4 字少（proof 最多 3 行）；5 强调色只给一处（每种主角规定给谁）。位置单位 u = 画布高 / 100，画布 80u × 100u（4:5）。
// 每种主角一个排法（下面 H），出来的是 poster_card.js 认的数据（glyphs / subjects / blocks / tags / caption），自检照旧全跑。
// 新的主角种类：catalog/poster_brief.yaml 加一条 + 这里加一个排法。
const path = require('path'), fs = require('fs');
const { L, esc } = require('./layouts');
const ROOT = path.join(__dirname, '..');
const SUBJ = JSON.parse(require('child_process').execFileSync((process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3')), ['-c', 'import yaml,json,sys;print(json.dumps(yaml.safe_load(open(sys.argv[1]))["subjects"]))', path.join(ROOT, 'catalog', 'subjects.yaml')]).toString());
const aspect = f => { const m = fs.readFileSync(path.join(ROOT, f), 'utf8').match(/viewBox="[\d.]+ [\d.]+ ([\d.]+) ([\d.]+)"/); return m ? m[2] / m[1] : 1; };
const wid = s => [...String(s).replace(/\n/g, '')].reduce((a, c) => a + (c.charCodeAt(0) < 128 ? .5 : 1), 0);

// 先量再排（2026-12-01，本人：「字段全不全影响内容，海报设计不应该有缺陷」）：
// 底部说明（结论 + 佐证）先排好、量出它的顶边，剩下的就是主角区 zone = { T: 主角区顶, S: 主角区高 × k }。
// 每种主角的大小、位置都按 S 的比例给，不写死；render_poster.js 再按实际量到的主角外框调 k（撑满、不出界），见 fit()。
const object = (name, left, top, h, rotate = 5) => { const f = SUBJ[name].file, a = aspect(f), w = Math.min(h / a, 36); return { image: path.relative(ROOT, path.join(ROOT, f)), abs: true, left, top, w: +w.toFixed(1), rotate }; };

const H = {
  // 一个大字（+ 实物）：大字左边出血，实物在右边压住大字一角，标签贴在实物上
  glyph: (h, spec, { T, S }) => ({
    glyphs: [{ ch: h.ch, left: -4, top: T, size: +(S * (h.object ? .96 : 1.05)).toFixed(1), ...(h.tag ? {} : { hot: true, focus: true }) }],
    subjects: h.object ? [object(h.object, 38, T + S * .04, S * .8)] : [],
    tags: h.tag ? [{ text: h.tag, left: h.object ? 49 : 42, top: +(T + S * (h.object ? .62 : .8)).toFixed(1), rotate: 5, focus: true }] : [] }),
  // 数字：数字就是主角，强调色给它；宽度由 fit() 管，不出界
  number: (h, spec, { T, S }) => ({
    glyphs: [{ ch: h.value, left: 3, top: T, size: +(S * .85).toFixed(1), hot: true, focus: true, track: -.04, whole: true }],
    subjects: h.object ? [object(h.object, 44, T + S * .3, S * .6)] : [], tags: h.tag ? [{ text: h.tag, left: 6, top: +(T + S * .88).toFixed(1), note: true }] : [] }),
  // 一个词：按行堆成大字，行行错开；带 [ ] 的那行（没有就最后一行）上强调色；多个字不出血（fit() 管宽度）
  word: (h, spec, { T, S }) => { let ls = h.text.split('\n');
    if (ls.length === 1 && [...ls[0].replace(/[\[\]]/g, '')].length >= 4 && !/[A-Za-z0-9]/.test(ls[0])) { const t = ls[0].replace(/[\[\]]/g, ''), m = Math.ceil(t.length / 2); ls = [t.slice(0, m), (/\[/.test(ls[0]) ? '' : '') + t.slice(m)]; }   // 一行 4 个汉字以上：拆两行，主角才能撑满主角区（不然被宽度卡住，上下全空）。英文缩写不拆（AIGC 拆开就不是一个词了）
    const size = S / (ls.length * .98 + .02);
    const pick = ls.some(l => /\[.*\]/.test(l)) ? ls.findIndex(l => /\[.*\]/.test(l)) : ls.length - 1;
    return { glyphs: ls.map((l, i) => ({ ch: l.replace(/[\[\]]/g, ''), left: 3 + i * 5, top: +(T + i * size * .98).toFixed(1), size: +size.toFixed(1), ...(i === pick ? { hot: true, focus: true } : {}), track: -.04, whole: true })) }; },
  // 对撞：两个字一大一小、一黑一亮、斜着错开，各带一行小注；强调色给后一个（反转的那个）
  clash: (h, spec, { T, S }) => ({
    glyphs: [{ ch: h.a, left: -3, top: +(T + S * .04).toFixed(1), size: +(S * .73).toFixed(1) }, { ch: h.b, right: -5, top: +(T + S * .15).toFixed(1), size: +(S * .77).toFixed(1), hot: true, focus: true }],
    tags: [{ text: h.a_note, left: 6, top: +(T + S * .8).toFixed(1), note: true }, { text: h.b_note, left: 41, top: +(T + S * .02).toFixed(1), note: true }] }),
  // 手机：界面取配图规格的 ui，缩小、去色、斜放当实物；后面压一个大字，标签指出要看的地方
  device: (h, spec, { T, S }) => { const ph = S * .98, sc = +((ph * 13.5 - 24) / 844).toFixed(3), w = +(390 * sc / 13.5).toFixed(1), d = { ...spec.data, scale: sc, notes: [] };
    return { glyphs: h.ch ? [{ ch: h.ch, left: -4, top: +(T + S * .04).toFixed(1), size: +(S * .86).toFixed(1) }] : [],
      blocks: [{ html: L.ui(d), left: 44, top: T - 1, w, h: +ph.toFixed(1), rotate: 4, cls: 'subj x-device' }],
      tags: [{ text: h.tag, left: 30, top: +(T + S * .66).toFixed(1), rotate: -4, focus: true }] }; },
  // 两层：两张纸叠着，上面一张写着画面上的东西，下面一张露出文件里的那个词；强调色给下面那个词
  stack: (h, spec, { T, S }) => { const sh = +(S * .46).toFixed(1), fs = `font-size:calc(var(--u) * ${(S * .17).toFixed(1)})`;
    return { blocks: [
      { html: `<div class="x-sheet back" style="height:calc(var(--u) * ${sh})"><span class="lb">${esc(h.bottom)}</span><b class="focus" style="${fs}">${esc(h.bottom_show)}</b></div>`, left: 20, top: +(T + S * .52).toFixed(1), w: 56, rotate: -4, cls: 'x-plane' },
      { html: `<div class="x-sheet" style="height:calc(var(--u) * ${sh})"><span class="lb">${esc(h.top)}</span><b style="${fs}">${esc(h.top_show)}</b></div>`, left: 5, top: +(T + S * .02).toFixed(1), w: 52, rotate: 3, cls: 'x-plane' }] }; },
};

const norm = s => String(s).replace(/[\s，。；：、！？,.;:!?「」\[\]]/g, '');
// brief → poster_card 的数据。zone = 主角区（u），k = 主角缩放（fit() 调）。底部说明：标题 = 一句话结论，下面 = 佐证（和结论重复的不要）
function compose(brief, spec, zone = { T: 8, H: 52 }, k = 1) {
  const h = brief.hero, f = H[h.kind]; if (!f) throw new Error(`主角种类 ${h.kind} 还没有排法`);
  const d = f(h, spec, { T: zone.T, S: zone.H * k });
  const L0 = norm(brief.line), proof = (brief.proof || []).filter(p => { const n = norm(p); return n && !L0.includes(n) && !n.includes(L0); });
  return { kicker: brief.kicker || '', glyphs: d.glyphs || [], subjects: d.subjects || [], blocks: d.blocks || [], tags: d.tags || [],
    deco: zone.capTop ? [{ rules: 7, right: 0, top: +(zone.capTop + 1.5).toFixed(1) }] : [],   // 细线放在说明区右上角，永远压不到主角
    caption: { left: 7, bottom: 6, w: 66, title: brief.line, lines: proof } };
}
module.exports = { compose, H };
