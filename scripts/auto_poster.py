"""海报式自动排版（第二步，auto-v0.2）：一个配图节点选了海报式，规则自己定大字、主体、标签、说明，再从版面库里逐个试，第一个自检全过的就用。

python3 scripts/auto_poster.py <文章目录> <F号> [--palette effects.json] [-o 输出目录]

规则（catalog/effects.yaml 的 auto 段 + catalog/subjects.yaml + catalog/poster_layouts.yaml）：
- 主体：素材库每个主体有一串 tags，数它们在这个节点文字里出现几次（每个词封顶），取最高；同一篇里已经用过的不再用
- 大字：从标题、眉题、焦点那行里取候选字，按「在标题里、在眉题里、在焦点里、是这个主体配得上的字、是标题最后一个字」加分，
  正文里最常见的字（的、图这类）扣分；同一篇用过的字不再用
- 标签：焦点那行里有「」引号就用引号里的话，否则用焦点那行的主语（7 个字以内）；正文里反复出现的大写英文缩写（如 AIGC）做划掉的标签
- 说明：标题用配图规格的标题（figure-specs.json），每行用「主语，结论。」，眉题用规格的 sub
- 版面：先试形状和主体对得上的，再试其他；每个都真出图跑自检（大字露出、主体露出、说明不压字和主体、不出界、IP 水印），第一个全过的用
新加的主体素材、版面写进 catalog/ 就自动进候选，不用改这里。
"""
import argparse, collections, json, pathlib, re, subprocess, sys, tempfile, yaml
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent
AUTO = yaml.safe_load((ROOT / "catalog" / "effects.yaml").read_text(encoding="utf-8"))["auto"]
SUBJ = yaml.safe_load((ROOT / "catalog" / "subjects.yaml").read_text(encoding="utf-8"))["subjects"]
LAY = yaml.safe_load((ROOT / "catalog" / "poster_layouts.yaml").read_text(encoding="utf-8"))["layouts"]
cjk = lambda s: [c for c in s if "一" <= c <= "鿿"]
S = lambda x: x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)


ASPECT = {"tall": 1.9, "square": 1.08, "wide": 0.7}   # 版面库里三种形状原版主体的大致 高 / 宽


def aspect(file):
    m = re.search(r'viewBox="[\d.]+ [\d.]+ ([\d.]+) ([\d.]+)"', (ROOT / file).read_text(encoding="utf-8"))
    return float(m[2]) / float(m[1]) if m else 1


def shape(file):
    r = aspect(file)
    return "tall" if r > 1.3 else "wide" if r < 0.8 else "square"


def load(art, fid):
    art = pathlib.Path(art)
    node = next(n for n in json.loads((art / "figure_chain.json").read_text(encoding="utf-8"))["nodes"] if n["fid"] == fid)
    specs = json.loads((art / "figure-specs.json").read_text(encoding="utf-8")) if (art / "figure-specs.json").exists() else {}
    md = next((art / f for f in ("article.with-images.md", "article.md") if (art / f).exists()), None)
    return node, specs.get(fid, {}).get("data", {}), md.read_text(encoding="utf-8") if md else ""


def copy(node, spec, article):
    """说明、眉题、焦点标签、划掉的标签：都从配图规格和配图链里取原话"""
    need = node["need"]; els = node["elements"]
    rows = [(r["k"], r["v"]) for r in spec.get("rows", []) if isinstance(r, dict) and isinstance(r.get("k"), str) and isinstance(r.get("v"), str)]
    subj_idx = [i for i, e in enumerate(els) if e["role"] == "subject"]
    if not rows:   # 规格里没有「主语—结论」行，就用配图链的 主语 + 结论 两两配；连主语都没有，就用文字元素
        rows = [(S(els[i]["content"]), S(next((d["content"] for d in els if d.get("of") == i), ""))) for i in subj_idx] + [(S(e["content"]), "") for e in els if e["role"] == "text"]
    fi = spec.get("focus") if isinstance(spec.get("focus"), int) else next((k for k, i in enumerate(subj_idx) if any(d.get("emphasis") == "焦点" and d.get("of") == i for d in els)), len(rows) - 1)
    frow = rows[fi] if 0 <= fi < len(rows) else ("", "")
    focus_el = S(next((e["content"] for e in els if e.get("emphasis") == "焦点"), ""))
    title = spec.get("title") or re.match(r"[^；？]*[？]?", need["after_seeing"])[0]   # 没有规格标题，取看完要明白的第一句（问句带问号）
    ms = need.get("must_see", "").split("，")[0]
    kicker = spec.get("sub") if len(spec.get("sub") or "") <= 14 else ""
    kicker = kicker or (ms if len(ms) <= 10 else "")   # 眉题宁缺不截断
    answer = spec.get("answer", "") if isinstance(spec.get("answer"), str) else ""
    q = re.findall(r"「([^」]{1,8})」", "".join(frow) + focus_el + need["after_seeing"]) + re.findall(r"\[([^\]]{1,8})\]", answer)
    clause = next((x for x in re.split(r"[？，；。]", focus_el) if 0 < len(x) <= 7), None)
    tag = q[0] if q else (frow[0] if 0 < len(frow[0]) <= 7 else clause)
    caps = collections.Counter(re.findall(r"\b[A-Z]{3,}\b", article))
    ghost = next((w for w, n in caps.most_common() if n >= 2 and w not in (tag or "")), None)
    lines = [(f"{k}，{v}" if k and v else k or v).rstrip("。？") for k, v in rows]
    if len(lines) > 3: lines = ["；".join(lines[i:i + 2]) for i in range(0, len(lines), 2)]   # 行太多，两条并一行
    lines = [l + "。" for l in lines]
    quoted = "".join(re.findall(r"「([^」]*)」", title + "".join(frow) + focus_el + need["after_seeing"])) + (tag if q else "")
    return {"title": title, "kicker": kicker, "lines": lines, "tag": tag, "ghost": ghost, "focus_text": "".join(frow) + focus_el, "quoted": quoted}


def pick_subject(node, spec, used=()):
    need = node["need"]
    text = "".join([json.dumps(spec, ensure_ascii=False), *map(S, [need["after_seeing"], need.get("must_see", ""), need.get("reader_before", ""), *need.get("terms", []), *[e["content"] for e in node["elements"]]])])
    cap = AUTO["poster_subject"]["per_tag_cap"]; rows = []
    for name, s in SUBJ.items():
        hit = {t: min(text.count(t), cap) for t in s["tags"] if t in text}
        rows.append((sum(hit.values()) - (100 if name in used else 0), name, hit))
    rows.sort(key=lambda r: -r[0])
    return rows


def pick_glyph(c, subject, article, used=()):
    W = AUTO["poster_glyph"]; stop = set(AUTO["poster_stop"])
    common = {ch for ch, _ in collections.Counter(cjk(article)).most_common(W["common_top"])}
    T, K, F, H = cjk(c["title"]), cjk(c["kicker"]), cjk(c["focus_text"]), SUBJ[subject]["glyphs"] if subject else []
    last = next((ch for ch in reversed(T) if ch not in stop), None); rows = []
    for ch in dict.fromkeys(T + K + F + H):
        if ch in stop or ch in used or ch in c["quoted"]: continue   # 引号里的话已经做成标签，大字不再重复它
        why = {k: W[k] for k, ok in (("title", ch in T), ("kicker", ch in K), ("focus", ch in F), ("subject_hint", ch in H), ("title_last", ch == last)) if ok}
        if ch in common: why["common_penalty"] = -W["common_penalty"]
        rows.append((sum(why.values()), ch, why))
    rows.sort(key=lambda r: -r[0])
    return rows


def core(art, fid, used_glyphs=(), used_subjects=()):
    node, spec, article = load(art, fid); c = copy(node, spec, article)
    subs = pick_subject(node, spec, used_subjects); s_sc, subj, s_hit = subs[0]
    gl = pick_glyph(c, subj, article, used_glyphs); g_sc, ch, g_why = gl[0]
    second = f"，第二名「{gl[1][1]}」{gl[1][0]} 分" if len(gl) > 1 else ""
    why = (f"自动：主体 {subj}（{'、'.join(f'{k}×{v}' for k, v in s_hit.items()) or '没有词对上'}，第二名 {subs[1][1]} {subs[1][0]} 分）；"
           f"大字「{ch}」（{' '.join(f'{k}{v:+d}' for k, v in g_why.items())} = {g_sc}{second}）")
    return c, subj, ch, why, s_sc


def build(c, subj, ch, lay, art):
    L = LAY[lay]; rel = lambda f: str(pathlib.Path("../" * len(pathlib.Path(art).resolve().relative_to(ROOT).parts)) / f)
    tags = []
    if c["tag"]: tags.append({"text": c["tag"], **L["focus"], "focus": True})
    if c["ghost"] and "ghost" in L: tags.append({"text": c["ghost"], **L["ghost"], "ghost": True})
    g = {"ch": ch, **L["glyph"]}
    if not c["tag"]: g.update(hot=True, focus=True)   # 没有标签，强调色给大字
    sj = dict(L["subject"]); sj["w"] = round(sj["w"] * (ASPECT[L["shape"]] / aspect(SUBJ[subj]["file"])) ** .5, 1)   # 主体和版面原版形状不同时，按面积相当换算宽度
    return {"kicker": c["kicker"], "layout": lay, "glyphs": [g], "subjects": [{"image": rel(SUBJ[subj]["file"]), **sj}],
            "tags": tags, "deco": L.get("deco", []), "caption": {**L["caption"], "title": c["title"], "lines": c["lines"]}}


def layout(art, fid, palette_spec, scene="wechat", used_glyphs=(), used_subjects=(), out=None):
    """逐个版面出图自检，返回 (poster 块, why, 每个版面的结果)"""
    art = pathlib.Path(art); c, subj, ch, why, s_sc = core(art, fid, used_glyphs, used_subjects)
    if s_sc <= 0: return None, why + f"；素材库里没有对得上的主体，先补一个素材（catalog/subjects.yaml）", []
    want = shape(SUBJ[subj]["file"]); order = sorted(LAY, key=lambda k: LAY[k]["shape"] != want)
    tries = []; out = pathlib.Path(out or tempfile.mkdtemp())
    for lay, k in [(l, k) for l in order for k in AUTO["poster_glyph_scale"]]:
        if tries and tries[-1]["layout"] == lay and not all("压在大字" in e for e in tries[-1]["errs"]): continue   # 不是大字压说明的毛病，缩字没用，换下一个版面
        p = build(c, subj, ch, lay, art); p["glyphs"][0]["size"] = round(p["glyphs"][0]["size"] * k, 1)
        tmp = art / f".auto_poster.{fid}.tmp.json"
        tmp.write_text(json.dumps({"scene": scene, "figure_chain": "figure_chain.json", "palette": palette_spec, "nodes": {fid: {"effect": "海报式", "why": "自动排版试版面", "out": f"{fid}.png", "poster": p}}}, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run(["node", str(HERE / "render_poster.js"), str(tmp), str(out), "--only", fid], capture_output=True, text=True, cwd=ROOT); tmp.unlink()
        bad = [l[2:] for l in r.stdout.splitlines() if l.startswith("✗ " + fid) and "海报式只给" not in l]   # 该不该用海报式是第一步的事，这里只管版面
        if "海报式 ·" not in r.stdout: bad.append((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "出图失败")
        tries.append({"layout": lay, "scale": k, "errs": bad})
        if not bad: return p, why + f"；版面「{lay}」{'' if k == 1 else f'，大字缩到 {k}'}（主体是 {want} 形，试到第 {len(tries)} 次自检全过）", tries
    return None, why + "；版面库里没有一个自检全过", tries


def pick_info(art, fid, used_glyphs=()):
    """海报式 · 信息版只要大字和眉题（版式按规格的 type，不用挑主体和版面）"""
    node, spec, article = load(art, fid); c = copy(node, spec, article)
    gl = pick_glyph(c, None, article, used_glyphs)
    return {"glyph": gl[0][1] if gl else None, "kicker": c["kicker"], "why": f"大字「{gl[0][1]}」（{' '.join(f'{k}{v:+d}' for k, v in gl[0][2].items())} = {gl[0][0]}）" if gl else "没有合适的大字"}


if __name__ == "__main__":
    if sys.argv[1:2] == ["info"]:   # python3 scripts/auto_poster.py info <文章目录> F03 [已用的大字…]
        print(json.dumps(pick_info(sys.argv[2], sys.argv[3], sys.argv[4:]), ensure_ascii=False)); sys.exit(0)
    ap = argparse.ArgumentParser(); ap.add_argument("art"); ap.add_argument("fid"); ap.add_argument("--palette"); ap.add_argument("-o")
    x = ap.parse_args(); art = pathlib.Path(x.art)
    eff = json.loads(pathlib.Path(x.palette or art / "effects.json").read_text(encoding="utf-8"))
    p, why, tries = layout(art, x.fid, eff.get("palette") or eff.get("theme"), eff.get("scene", "wechat"), out=x.o)
    print(why)
    for t in tries: print(f"  {t['layout']} ×{t['scale']}：{'自检全过' if not t['errs'] else '；'.join(t['errs'])}")
    if p: print(json.dumps(p, ensure_ascii=False, indent=1))
    sys.exit(0 if p else 1)
