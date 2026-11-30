"""配色库（小绿书、封面海报用）：themes/*.json 里带 palette 字段的主题。

python3 scripts/palette.py list                  列出配色库和各自适合的选题
python3 scripts/palette.py pick NAME TEXT        NAME 不空就用它；空就按 TEXT（标题 + 正文）和各套的 fits 关键词推荐一套
python3 scripts/palette.py check NAME            配色规则自检，输出 JSON 错误列表

配色规则（2026-11-30 定）：版式规范固定，配色每次按选题挑；不管挑哪套，都要守这几条——
  1. 每套只有纸（底）、墨（字）、一个强调色；辅助色只能是墨的浅一级，不能是第二种彩色
  2. 底和字都不用纯白、纯黑
  3. 不用渐变
  4. 强调色全图只出现一处（这条在 render_xiaolvshu.js 按卡片查）
"""
import json, re, sys, pathlib
TH = pathlib.Path(__file__).resolve().parent.parent / "themes"

def load(name):
    return json.loads((TH / f"{name}.json").read_text(encoding="utf-8"))

def library():
    out = []
    for f in sorted(TH.glob("*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        if "palette" in t: out.append(t)
    return out

def rgb(c):
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", c.strip())
    if m: return tuple(int(m.group(1)[i:i+2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(([\d\s,\.]+)\)", c.strip())
    if m: return tuple(int(float(v)) for v in m.group(1).split(",")[:3])
    return None

def sat(c):
    r, g, b = (v / 255 for v in c); mx, mn = max(r, g, b), min(r, g, b)
    return 0 if mx == 0 else (mx - mn) / mx

def check(name):
    t, e = load(name), []
    if "palette" not in t: e.append(f"配色 {name} 不在配色库里（themes/{name}.json 没有 palette 字段）")
    C = t["color"]; hot = C["accent"]["hot"]
    pure = lambda c: c and (min(c) >= 250 or max(c) <= 8)
    for k, v in C["page"].items():
        if pure(rgb(v)): e.append(f"配色 {name} 的底色 {k}={v} 是纯白或纯黑")
    stops = re.findall(r"#[0-9a-fA-F]{6}", C["accent"].get("gradient", ""))
    if len({s.lower() for s in stops}) > 1: e.append(f"配色 {name} 用了渐变：{C['accent']['gradient']}")
    for sk, s in C["surfaces"].items():
        txt = rgb(s["--m-text"])
        if pure(txt): e.append(f"配色 {name}（{sk}）的字色 {s['--m-text']} 是纯白或纯黑")
        for k in ("--m-sub", "--m-acc", "--m-bad"):
            c = rgb(s[k])
            if c and s[k].lower() != hot.lower() and sat(c) > .35 and abs(sat(c) - sat(txt)) > .2:
                e.append(f"配色 {name}（{sk}）的 {k}={s[k]} 是第二种彩色，只能用墨的浅一级")
    return e

def pick(name, text):
    if name:
        return {"name": name, "why": "指定"}
    best, score = None, -1
    for t in library():
        s = sum(text.count(k) for k in t["palette"]["fits"])
        if s > score: best, score = t, s
    hit = [k for k in best["palette"]["fits"] if k in text]
    return {"name": best["name"], "why": f"选题里出现「{'、'.join(hit[:4])}」，{best['palette']['mood']}" if hit else f"没有明显的选题词，用 {best['name']}"}

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "list":
        for t in library(): print(f"{t['name']:<14} {t['label']}\n{'':<14} 适合：{'、'.join(t['palette']['fits'])}；{t['palette']['mood']}")
    elif a[0] == "pick": print(json.dumps(pick(a[1] if len(a) > 1 else "", a[2] if len(a) > 2 else ""), ensure_ascii=False))
    elif a[0] == "check": print(json.dumps(check(a[1]), ensure_ascii=False))
