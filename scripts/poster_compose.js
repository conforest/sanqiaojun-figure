// 海报式 · 按作图需求（brief）排版（2026-12-01）。不是套模板，是把海报的底层逻辑写成排法：
// 1 一张图只讲一句话（brief.line，压在底部）；2 一个主角占画面上面六成（hero），大小悬殊；3 主角出血、略斜、和别的元素穿插；
// 4 字少（proof 最多 3 行）；5 强调色只给一处（每种主角规定给谁）。位置单位 u = 画布高 / 100，画布 80u × 100u（4:5）。
// 每种主角一个排法（下面 H），出来的是 poster_card.js 认的数据（glyphs / subjects / blocks / tags / caption），自检照旧全跑。
// 新的主角种类：catalog/poster_brief.yaml 加一条 + 这里加一个排法。
const path = require('path'), fs = require('fs');
const { L, esc } = require('./layouts');
const ROOT = path.join(__dirname, '..');
const SUBJ = JSON.parse(require('child_process').execFileSync('python3', ['-c', 'import yaml,json,sys;print(json.dumps(yaml.safe_load(open(sys.argv[1]))["subjects"]))', path.join(ROOT, 'catalog', 'subjects.yaml')]).toString());
const aspect = f => { const m = fs.readFileSync(path.join(ROOT, f), 'utf8').match(/viewBox="[\d.]+ [\d.]+ ([\d.]+) ([\d.]+)"/); return m ? m[2] / m[1] : 1; };
const wid = s => [...String(s).replace(/\n/g, '')].reduce((a, c) => a + (c.charCodeAt(0) < 128 ? .5 : 1), 0);

// 实物：按形状给宽度（竖长的窄一点，横宽的宽一点），面积大致相当
const object = (name, left, top, area = 900, rotate = 5) => { const f = SUBJ[name].file, a = aspect(f), w = Math.round(Math.sqrt(area / a)); return { image: path.relative(ROOT, path.join(ROOT, f)), abs: true, left, top, w, rotate }; };

const H = {
  // 一个大字（+ 实物）：大字左边出血，实物在右边压住大字一角，标签贴在实物上
  glyph: h => ({
    glyphs: [{ ch: h.ch, left: -4, top: 7, size: h.object ? 50 : 60, ...(h.tag ? {} : { hot: true, focus: true }) }],
    subjects: h.object ? [object(h.object, 38, 9)] : [],
    tags: h.tag ? [{ text: h.tag, left: h.object ? 49 : 40, top: h.object ? 40 : 52, rotate: 5, focus: true }] : [],
    deco: [{ rules: 7, right: 0, top: 70 }],
  }),
  // 数字：数字就是主角，占满宽，强调色给它
  number: h => { const n = wid(h.value); return {
    glyphs: [{ ch: h.value, left: -3, top: 6, size: Math.min(46, 150 / n), hot: true, focus: true, track: -.04 }],
    subjects: h.object ? [object(h.object, 40, 26)] : [], tags: h.tag ? [{ text: h.tag, left: 8, top: 58, rotate: -3, note: true }] : [],
    deco: [{ rules: 7, right: 0, top: 4 }] }; },
  // 一个词：按行堆成大字，字号按最长那行撑满宽；带 [ ] 的那行（没有就最后一行）上强调色
  word: h => { const ls = h.text.split('\n'), n = Math.max(...ls.map(wid)), size = Math.min(34, 74 / n);
    const pick = ls.some(l => /\[.*\]/.test(l)) ? ls.findIndex(l => /\[.*\]/.test(l)) : ls.length - 1;
    return { glyphs: ls.map((l, i) => ({ ch: l.replace(/[\[\]]/g, ''), left: -2 + i * 6, top: 8 + i * size * .98, size, ...(i === pick ? { hot: true, focus: true } : {}), track: -.04 })),
      tags: [], deco: [{ ring: 22, right: -8, top: 6 }] }; },
  // 对撞：两个字一大一小、一黑一亮、斜着错开，各带一行小注；强调色给后一个（反转的那个）
  clash: h => ({
    glyphs: [{ ch: h.a, left: -3, top: 9, size: 38 }, { ch: h.b, right: -5, top: 15, size: 40, hot: true, focus: true }],
    tags: [{ text: h.a_note, left: 6, top: 49, rotate: 0, note: true }, { text: h.b_note, left: 41, top: 13, rotate: 0, note: true }],
    deco: [{ rules: 7, left: 0, top: 6 }],
  }),
  // 手机：界面取配图规格的 ui，缩小、去色、斜放当实物；后面压一个大字，标签指出要看的地方
  device: (h, spec) => { const w = 23, d = { ...spec.data, scale: +(w * 13.5 / 390).toFixed(3), notes: [] };   // 手机宽 23u，高随真实比例（约 51u），压不到底部说明
    return { glyphs: h.ch ? [{ ch: h.ch, left: -4, top: 8, size: 48 }] : [],
      blocks: [{ html: L.ui(d), left: 45, top: 5, w, h: +((844 * d.scale + 24) / 13.5).toFixed(1), rotate: 4, cls: 'subj x-device' }],
      tags: [{ text: h.tag, left: 30, top: 42, rotate: -4, focus: true }], deco: [{ rules: 7, right: 0, top: 70 }] }; },
  // 两层：两张纸叠着，上面一张写着画面上的东西，下面一张露出文件里的那个词；强调色给下面那个词
  stack: h => ({
    blocks: [
      { html: `<div class="x-sheet back"><span class="lb">${esc(h.bottom)}</span><b class="focus">${esc(h.bottom_show)}</b></div>`, left: 20, top: 24, w: 56, rotate: -4, cls: 'x-plane' },
      { html: `<div class="x-sheet"><span class="lb">${esc(h.top)}</span><b>${esc(h.top_show)}</b></div>`, left: 5, top: 8, w: 52, rotate: 3, cls: 'x-plane' }],
    glyphs: [], tags: [], deco: [{ rules: 7, right: 0, top: 70 }],
  }),
};

// brief → poster_card 的数据。底部说明：标题 = 一句话结论，下面 = 佐证
function compose(brief, spec) {
  const h = brief.hero, f = H[h.kind]; if (!f) throw new Error(`主角种类 ${h.kind} 还没有排法`);
  const d = f(h, spec);
  return { kicker: brief.kicker || '', glyphs: d.glyphs || [], subjects: d.subjects || [], blocks: d.blocks || [], tags: d.tags || [], deco: d.deco || [],
    caption: { left: 7, bottom: 6, w: 66, title: brief.line, lines: brief.proof || [] } };
}
module.exports = { compose, H };
