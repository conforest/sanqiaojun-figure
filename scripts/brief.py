"""配图需求的预设字段（brief）：一句话结论、主角、佐证（2026-12-01）。

两头用法（本人：「每个模块交接给下一个模块的需求描述，下一个模块可以按需提取，拿到就能当作输入」）：
- 配图需求那边（scripts/figure_chain.py build）：写需求时一起填 brief，出产物前用 check() 自检，不合格是它自己的错误。
- 作图这边（render_poster.js）：用 fill() 按需取用。字段齐就照用；缺了、超了不打回，按固定规则从已有字段补位、截短，同样的输入永远同样的结果。

python3 scripts/brief.py check <文章目录> [F06 …]     配图需求自检
python3 scripts/brief.py fill <文章目录> F06           看作图这边实际用的 brief（补了哪些）
规则在 catalog/poster_brief.yaml。字数：中文一个字算 1，英文、数字算 0.5。
"""
import json, pathlib, re, sys, yaml
ROOT = pathlib.Path(__file__).resolve().parent.parent
B = yaml.safe_load((ROOT / "catalog" / "poster_brief.yaml").read_text(encoding="utf-8"))
SUBJ = yaml.safe_load((ROOT / "catalog" / "subjects.yaml").read_text(encoding="utf-8"))["subjects"]


def width(s):
    s = re.sub(r"[\[\]]", "", s)
    return sum(.5 if ord(c) < 128 else 1 for c in s if c != "\n")


def check(fid, b, spec=None):
    """返回给配图需求的话（每条：缺什么 / 超什么 / 怎么改）"""
    F, out = B["fields"], []
    if not b: return [f"{fid} 没有 need.brief：海报式要一句话结论（line）、主角（hero）、佐证（proof），请配图需求补"]
    for k, R in F.items():
        if R.get("need") and not b.get(k): out.append(f"{fid} 缺 brief.{k}（{R['desc']}）")
    if b.get("line"):
        ls = b["line"].split("\n")
        if len(ls) > F["line"]["max_lines"]: out.append(f"{fid} 结论 {len(ls)} 行，最多 {F['line']['max_lines']} 行，请压成一句")
        out += [f"{fid} 结论这行「{l}」{width(l):g} 字，每行最多 {F['line']['max_per_line']} 字" for l in ls if width(l) > F["line"]["max_per_line"]]
    if b.get("kicker") and width(b["kicker"]) > F["kicker"]["max"]: out.append(f"{fid} 眉题「{b['kicker']}」超过 {F['kicker']['max']} 字")
    P = b.get("proof") or []
    if len(P) > F["proof"]["max_items"]: out.append(f"{fid} 佐证 {len(P)} 行，最多 {F['proof']['max_items']} 行，请合并或删掉次要的")
    out += [f"{fid} 佐证「{p}」{width(p):g} 字，每行最多 {F['proof']['max_each']} 字" for p in P if width(p) > F["proof"]["max_each"]]
    h = b.get("hero") or {}
    if h:
        H = B["heroes"].get(h.get("kind"))
        if not H: return out + [f"{fid} 主角种类「{h.get('kind')}」还没有。现有：{'、'.join(B['heroes'])}。要新的种类，作图这边先新增（catalog/poster_brief.yaml + scripts/poster_compose.js）"]
        for k, mx in H["fields"].items():
            if k not in h and k not in H.get("optional", []): out.append(f"{fid} 主角 {h['kind']} 缺 {k}")
            elif k in h and width(str(h[k]).replace("\n", "")) > mx: out.append(f"{fid} 主角 {h['kind']}.{k}「{h[k]}」超过 {mx} 字")
        if h["kind"] == "word" and len(h.get("text", "").split("\n")) > H["max_lines"]: out.append(f"{fid} 主角 word 最多 {H['max_lines']} 行")
        if h.get("object") and h["object"] not in SUBJ: out.append(f"{fid} 主角的实物「{h['object']}」素材库里没有：作图这边先画一个，登记进 catalog/subjects.yaml")
        if H.get("needs_spec") and spec is not None and spec.get("type") != H["needs_spec"]:   # 配图需求自检时没有规格（spec=None），这条只在作图时看
            out.append(f"{fid} 主角 {h['kind']} 要配图规格里有 {H['needs_spec']}（figure-specs.json）")
    return out


STRIP = "还也就都已一"   # 取对撞字时跳过的虚字（「还在」取「在」，「没了」取「没」）


def _clip(t, n):   # 按字数截短（中文 1，英文 0.5），不在半个词处断：截到最后一个标点或空格
    out, w = "", 0
    for c in t:
        w += .5 if ord(c) < 128 else 1
        if w > n: break
        out += c
    if out == t: return t
    cut = max(out.rfind(x) for x in "，、；： ")
    return (out[:cut] if cut >= n * .5 else out).rstrip("，、；： ")


def fill(fid, b, node, spec):
    """作图这边按需取用：返回 (brief, 补位说明)。只读需要的字段：brief、配图规格（标题、行、焦点、结论）、配图链的焦点元素"""
    import auto_poster
    b, notes, F, H = json.loads(json.dumps(b or {})), [], B["fields"], B["heroes"]
    d = (spec or {}).get("data", {}); need = node.get("need", {}); els = node.get("elements", [])
    rows = [(r["k"], r["v"], r.get("ok")) for r in d.get("rows", []) if isinstance(r, dict) and isinstance(r.get("k"), str)]
    focus_el = next((e["content"] for e in els if e.get("emphasis") == "焦点" and isinstance(e.get("content"), str)), "")
    if not b.get("line"):
        b["line"] = d.get("title") or re.match(r"[^；？。]*[？]?", need.get("after_seeing", ""))[0]; notes.append("结论取配图规格的标题" if d.get("title") else "结论取「看完得出」第一句")
    ls = b["line"].split("\n")[:F["line"]["max_lines"]]
    if len(ls) == 1 and width(ls[0]) > F["line"]["max_per_line"]:   # 一行太长：在逗号处断成两行
        m = re.search(r"[，,]", ls[0]); ls = [ls[0][:m.end()], ls[0][m.end():]] if m else ls
    b["line"] = "\n".join(_clip(l, F["line"]["max_per_line"]) for l in ls)
    if not b.get("kicker"):
        k = d.get("sub") or need.get("must_see", "").split("，")[0]
        b["kicker"] = k if width(k) <= F["kicker"]["max"] else ""
    if not b.get("proof"):
        layers = [f"{l['name']}：{'、'.join(l['mods'])}" for l in d.get("layers", []) if isinstance(l, dict) and l.get("name")]
        extra = [x for x in d.get("notes", []) if isinstance(x, str)] + ([re.sub(r"[\[\]\n]", "", d["answer"])] if isinstance(d.get("answer"), str) else [])
        for src, why in ((["：".join((k, v)) for k, v, _ in rows], "配图规格的行"), (layers, "配图规格的层"), (extra, "配图规格的结论和注"),
                         ([e["content"] for e in els if e.get("role") in ("text", "data") and isinstance(e.get("content"), str)], "配图链的文字元素")):
            if src: b["proof"] = src; notes.append("佐证取" + why); break
    P = b.get("proof") or []
    if len(P) > F["proof"]["max_items"]: P = P[:F["proof"]["max_items"]]; notes.append("佐证超 3 行，取前 3 行")
    b["proof"] = [_clip(x, F["proof"]["max_each"]) for x in P]
    h = b.get("hero") or {}
    if h.get("kind") not in H or (H[h["kind"]].get("needs_spec") and (spec or {}).get("type") != H[h["kind"]]["needs_spec"]):
        tag = (re.findall(r"「([^」]{1,8})」", focus_el) or [None])[0] or (focus_el if 0 < width(focus_el) <= 8 else None)
        ok = [v for _, v, o in rows if o]; off = [v for _, v, o in rows if not o]
        first = lambda v: next((c for c in v if c not in STRIP and "\u4e00" <= c <= "\u9fff"), None)
        okc = {first(v) for v in ok}; offc = {first(v) for v in off}
        word = (re.findall(r"\[([^\]]{2,5})\]", d.get("answer", "")) if isinstance(d.get("answer"), str) else []) or [None]
        if (spec or {}).get("type") == "ui":
            marked = [r["k"] for g in d.get("app", {}).get("groups", []) for r in g.get("rows", []) if r.get("mark")]
            g = auto_poster.pick_glyph({"title": b["line"], "kicker": b["kicker"], "focus_text": focus_el, "quoted": ""}, "phone", "", ())
            h = {"kind": "device", "tag": tag or (marked[0] if marked else "看这里"), **({"ch": g[0][1]} if g else {})}; notes.append("主角：规格是界面 → 手机（后面压一个按规则挑的大字）")
        elif len([l for l in d.get("layers", []) if isinstance(l, dict)]) == 2:   # 两层的架构 → 叠着的两张纸
            l0, l1 = d["layers"]; pick = lambda l: (re.findall(r"「([^」]{1,8})」", "".join(l.get("mods", []))) or [_clip(l.get("mods", [""])[0], 8)])[0]
            h = {"kind": "stack", "top": _clip(l0["name"].split("·")[0].strip(), 6), "top_show": pick(l0), "bottom": _clip(l1["name"].split("·")[0].strip(), 6),
                 "bottom_show": word[0] if word[0] and width(word[0]) <= 8 else pick(l1)}; notes.append("主角：规格是两层 → 叠层")
        elif len(okc) == 1 and len(offc) == 1 and None not in okc | offc and okc != offc:   # 正反两种结果各只有一种说法，才是反差
            h = {"kind": "clash", "a": first(ok[0]), "a_note": _clip(next(k for k, v, o in rows if o), 8), "b": first(off[0]), "b_note": _clip(next(k for k, v, o in rows if not o), 8)}; notes.append("主角：规格里有对得上的正反两种结果 → 对撞")
        elif re.search(r"\d+(\.\d+)?%", focus_el + need.get("after_seeing", "")):
            h = {"kind": "number", "value": re.search(r"\d+(\.\d+)?%", focus_el + need.get("after_seeing", ""))[0]}; notes.append("主角：焦点里有数字 → 数字")
        elif word[0]:
            t = word[0]; t = t if width(t) <= 3 else t[:(len(t) + 1) // 2] + "\n" + t[(len(t) + 1) // 2:]
            h = {"kind": "word", "text": t}; notes.append("主角：规格结论里的 [ ] 词 → 词")
        else:
            c = {"title": b["line"], "kicker": b["kicker"], "focus_text": focus_el, "quoted": tag or ""}
            subs = auto_poster.pick_subject(node, d); s = subs[0][1] if subs and subs[0][0] > 0 else None
            g = auto_poster.pick_glyph(c, s, "", ())
            h = {"kind": "glyph", "ch": g[0][1] if g else b["line"][0], **({"object": s} if s else {}), **({"tag": tag} if tag else {})}; notes.append("主角：按规则挑大字" + ("和实物" if s else ""))
    b["hero"] = h
    return b, notes


def check_art(art, fids=None):
    art = pathlib.Path(art); chain = json.loads((art / "figure_chain.json").read_text(encoding="utf-8"))["nodes"]
    sf = art / "figure-specs.json"; specs = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
    out = []
    for n in chain:
        if fids and n.get("fid") not in fids: continue
        if not fids and n.get("fid") not in specs: continue
        out += check(n["fid"], n["need"].get("brief"), specs.get(n["fid"]))
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.path.insert(0, str(ROOT / "scripts"))
    if a and a[0] == "fill":   # python3 brief.py fill <文章目录> F06 [--json]：作图实际用的 brief
        art = pathlib.Path(a[1]); node = next(n for n in json.loads((art / "figure_chain.json").read_text(encoding="utf-8"))["nodes"] if n.get("fid") == a[2])
        sf = art / "figure-specs.json"; spec = (json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}).get(a[2])
        b, notes = fill(a[2], node["need"].get("brief"), node, spec)
        print(json.dumps({"brief": b, "notes": notes}, ensure_ascii=False, indent=None if "--json" in a else 1)); sys.exit(0)
    out = check_art(a[1], a[2:] or None)
    for e in out: print("✗ " + e)
    print("作图需求齐了" if not out else f"{len(out)} 处要配图需求补"); sys.exit(1 if out else 0)
