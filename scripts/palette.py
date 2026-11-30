"""配色库（小绿书、封面海报用）：themes/*.json 里带 palette 字段的主题。

python3 scripts/palette.py list                  列出配色库和各自适合的选题
python3 scripts/palette.py pick NAME TEXT        NAME 不空就用它；空就按 TEXT（标题 + 正文）和各套的 fits 关键词推荐一套
python3 scripts/palette.py check NAME            配色规则自检，输出 JSON 错误列表
python3 scripts/palette.py resolve SPEC SCENE    SPEC 是主题名，或 {"family": 家族, "<场景>": "light|dark"} 的 JSON；输出这个场景用哪套主题

配色家族（2026-11-30）：同一个强调色的明、暗两套算一个家族（比如推文橙：白卡纸 orange-paper / 黑卡纸 orange-card）。
一篇只用一个家族；各场景可以各自挑明或暗（比如推文用明、小绿书用暗），但强调色不能换。

配色规则（2026-11-30 定）：版式规范固定，配色每次按选题挑；不管挑哪套，都要守这几条——
  1. 每套只有纸（底）、墨（字）、一个强调色；辅助色只能是墨的浅一级，不能是第二种彩色
  2. 底和字都不用纯白、纯黑
  3. 不用渐变
  4. 强调色全图只出现一处（这条在 render_xiaolvshu.js 按卡片查）
  5. 强调色和底色对比度 ≥ 2.2（大字、标签读得清），字和底色 ≥ 7
  6. 同一个家族的明暗两档，强调色色相差 ≤ 10°（浅底压深、深底提亮可以，换颜色不行）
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

def lum(h):
    f = lambda c: c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4
    r, g, b = (v / 255 for v in rgb(h)); return .2126 * f(r) + .7152 * f(g) + .0722 * f(b)

def contrast(a, b):
    x, y = sorted([lum(a), lum(b)]); return (y + .05) / (x + .05)

def hue(h):
    import colorsys
    return colorsys.rgb_to_hls(*(v / 255 for v in rgb(h)))[0] * 360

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
    bg, txt = C["page"]["paper"], C["surfaces"]["paper"]["--m-text"]
    if contrast(hot, bg) < 2.2: e.append(f"配色 {name} 的强调色 {hot} 和底色 {bg} 对比度只有 {contrast(hot, bg):.2f}，至少 2.2")
    if contrast(txt, bg) < 7: e.append(f"配色 {name} 的字色和底色对比度只有 {contrast(txt, bg):.2f}，至少 7")
    P = t.get("palette")
    if P:
        for o in library():
            if o["name"] != name and o["palette"]["family"] == P["family"]:
                oh = o["color"]["accent"]["hot"]; d = abs(hue(hot) - hue(oh)); d = min(d, 360 - d)
                if d > 10: e.append(f"配色 {name} 和同家族的 {o['name']} 强调色色相差 {d:.0f}°，最多 10°（同一个家族只能换明暗，不能换颜色）")
    return e

def families():
    out = {}
    for t in library(): out.setdefault(t["palette"]["family"], {})[t["palette"]["tone"]] = t["name"]
    return out


def resolve(spec, scene):
    """spec：主题名，或 {"family", "<场景>": tone, "default": tone}。返回 (主题名, 错误列表)"""
    if isinstance(spec, str): return spec, []
    F = families(); fam = spec.get("family")
    if fam not in F: return None, [f"配色家族「{fam}」不在配色库里：{'、'.join(F)}"]
    tone = spec.get(scene) or spec.get("default") or next(iter(F[fam]))
    if tone not in F[fam]: return None, [f"配色家族「{fam}」没有{'浅色' if tone == 'light' else '深色'}（{tone}），只有 {'、'.join(F[fam])}"]
    return F[fam][tone], []


def pick(name, text):
    if name:
        return {"name": name, "why": "指定"}
    best, score = None, -1
    for t in library():   # 同分时浅色在前（一个家族明暗两档 fits 一样）
        s = sum(text.count(k) for k in t["palette"]["fits"]) + (.1 if t["palette"].get("tone") == "light" else 0)
        if s > score: best, score = t, s
    hit = [k for k in best["palette"]["fits"] if k in text]
    return {"name": best["name"], "why": f"选题里出现「{'、'.join(hit[:4])}」，{best['palette']['mood']}" if hit else f"没有明显的选题词，用 {best['name']}"}

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "list":
        for fam, tones in families().items():
            print(f"{fam}：" + " / ".join(f"{'浅' if k == 'light' else '深'} {v}" for k, v in tones.items()))
            for v in tones.values():
                t = load(v); print(f"    {v:<14} 适合：{'、'.join(t['palette']['fits'])}；{t['palette']['mood']}")
    elif a[0] == "pick": print(json.dumps(pick(a[1] if len(a) > 1 else "", a[2] if len(a) > 2 else ""), ensure_ascii=False))
    elif a[0] == "check": print(json.dumps(check(a[1]), ensure_ascii=False))
    elif a[0] == "resolve":
        spec = a[1]
        if spec.startswith("{"): spec = json.loads(spec)
        elif spec.endswith(".json"):   # 这篇的作图设置 effects.json：取它的 palette / theme
            E = json.loads(pathlib.Path(spec).read_text(encoding="utf-8")); spec = E.get("palette") or E.get("theme")
        name, errs = resolve(spec, a[2])
        print(json.dumps({"name": name, "errs": errs}, ensure_ascii=False))
