"""海报式作图需求（brief）检查：缺什么、超什么，打回给配图需求那边补。作图这边不猜意思。

python3 scripts/brief.py check <文章目录> [F06 …]     检查配图链里每个要出海报式的节点的 need.brief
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
        if H.get("needs_spec") and (not spec or spec.get("type") != H["needs_spec"]): out.append(f"{fid} 主角 {h['kind']} 要配图规格里有 {H['needs_spec']}（figure-specs.json）")
    return out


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
    if a and a[0] == "one":   # python3 brief.py one F06 '<brief json>' '<spec json>'：给 render_poster.js 用
        print(json.dumps(check(a[1], json.loads(a[2]), json.loads(a[3]) if len(a) > 3 else None), ensure_ascii=False)); sys.exit(0)
    out = check_art(a[1], a[2:] or None)
    for e in out: print("✗ " + e)
    print("作图需求齐了" if not out else f"{len(out)} 处要配图需求补"); sys.exit(1 if out else 0)
