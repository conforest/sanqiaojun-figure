#!/usr/bin/env python3
"""配图规划：从大纲和手法表算出哪几拍配图、配什么图，再检查。

  python3 plan_images.py plan  <outline.json> [techniques.json] -o images.json   按图需度选图，打印评分表（规则 docs/figure-need.md）
  python3 plan_images.py check <outline.json> images.json
  python3 plan_images.py vote  <outline.json> shapes-1.json shapes-2.json shapes-3.json -o outline.voted.json   三份独立标注投票
  python3 plan_images.py chain <outline.json> [techniques.json] --chain chain.json -o outline.json   配图链存进大纲（和场景无关）
  python3 plan_images.py slots images.json        打印每个配图位的注释行，交给写作照抄进稿子
配图在认知链（大纲）定稿时就规划好：每张图记下它在哪一拍（node.beat）、解决读者哪个卡点（stuck，取这一拍 closes 的 gap）、
图片文件出在哪（slot，默认 figures/<id>.png）。写作照 slots 的注释行留位，出图照 images.json 画到 slot，两边并行，
最后由 wechat-post 的 integrate.py 核对图文并出预览。
退出码：0 通过，1 有不通过。
规则：
  P1 每张图都对应大纲里存在的一拍
  P2 每节最多一张图
  P3 张数在 [3, 6] 之间，大约每两到三节一张
  P4 图里写的事实都来自这一拍的 support（source 自动带出处）
  P5 相邻两张图不是同一种
  P6 字数不超上限，不出现系统层叫法
  P7 需要真实截图的图，没给截图时标成待本人提供，不自己造
  P8 界面图：不出现品牌、昵称打码、标注编号和说明条数对得上；所有图不写制作备注
"""
import json, math, re, sys
from pathlib import Path
import yaml

HERE = Path(__file__).resolve().parents[1]
import os
TYPES = {t["id"]: t for t in yaml.safe_load((HERE / "image_types.yaml").read_text(encoding="utf-8"))["types"]}
BY_TECH = {h: t for t in TYPES.values() if t.get("enabled", True) for h in t["from"]}
PERSONA = Path(os.environ.get("SANQIAOJUN_PERSONA", HERE.parent / "profile" / "persona.yaml"))  # 人设文件（系统层叫法清单），可用环境变量指定


KIND2TYPE = {"flow": "flow", "layer": "arch", "compare": "compare", "ui": "ui", "number": "number"}
SEEN = ("验证", "说明性示例")            # 这些 support 类型 = 读者要亲眼看到
CHAIN_VERSION = "figure-chain-v1"
SCENES = HERE / "scenes"
UI_CUE = re.compile("打开|点开|找到|进入|页面|界面")   # 「屏幕」不算：「对着屏幕拍」不是让读者去看界面   # 界面图的硬条件：这一拍明确让读者去看某个屏幕


def cue(sh, text):
    """文字线索校正形状（盲测后加）：没有看屏幕的动作就不是界面图；有就一定是界面图。"""
    sh = sh or {"kind": "none"}
    has = bool(UI_CUE.search(text))
    if sh.get("kind") == "ui" and not has:
        return {"kind": "none", "was": "ui"}
    if has and sh.get("kind") not in ("ui", None):
        return dict(sh, kind="ui", elems=[e.split(":")[-1] for e in sh.get("elems", [])], see=True, was=sh.get("kind"))
    return sh


def vote(outline, shape_sets):
    """几份独立标注投票：每拍取多数的形状；同形状里取载荷居中的那份。"""
    from collections import Counter
    for n, nd in outline["nodes"].items():
        for b in nd["beats"]:
            c = [cue(s.get(n, {}).get(b["id"]), b["text"]) for s in shape_sets]
            k = Counter(x.get("kind", "none") for x in c).most_common(1)[0][0]
            same = sorted([x for x in c if x.get("kind", "none") == k], key=load)
            b["shape"] = same[len(same) // 2]
    return outline


def load(sh):
    """图里要同时摆出几格（docs/figure-need.md 第三节）。"""
    k, e, r = sh.get("kind", "none"), len(sh.get("elems", [])), len(sh.get("rels", []))
    if k == "flow": return e + r
    if k == "layer": return e + len({x.split(":")[0] for x in sh.get("elems", [])})
    if k == "compare": return e * (max(r, 1) + 1)
    if k == "ui": return e + 2
    if k == "number": return e
    return 0


def _norm(t):
    return re.sub(r"[\s「」“”『』（）()，。、；：:→]", "", t)


def _hit(word, text):
    w = _norm(word.split(":", 1)[-1])
    g = {w[k:k + 2] for k in range(len(w) - 1)} or {w}
    return len(w) >= 2 and sum(1 for x in g if x in text) / len(g) >= 0.6


def chain_hash(outline, order):
    """认知链指纹：节点顺序 + 每拍 id、缺口、原文。配图链记着它，对不上就说明认知链改了、配图链要重算。"""
    import hashlib
    raw = json.dumps([[n, [[b["id"], b.get("closes"), b["text"]] for b in outline["nodes"][n]["beats"]]] for n in order], ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def reuse_map(chain):
    """复用：认知链里，后面有几个节点用到了这个节点引入的概念（chain.json 的 introduces / uses）。"""
    ns = (chain or {}).get("nodes", [])
    return {n["id"]: [m["id"] for m in ns[i + 1:] if set(m.get("uses", [])) & set(n.get("introduces", []))] for i, n in enumerate(ns)}


def build_chain(outline, order, chain=None):
    """配图链：认知链里每一个有形状的拍都是一个配图节点。和场景无关，算完存进大纲，写作只读不重算。"""
    sup = outline.get("supports", {})
    reuse = reuse_map(chain)
    nodes = []
    for i, n in enumerate(order):
        nd = outline["nodes"][n]
        for b in nd["beats"]:
            sh = cue(b.get("shape"), b["text"])
            if sh.get("kind", "none") == "none":
                continue
            gap = next((g for g in nd.get("gaps", []) if g["id"] == b.get("closes")), {})
            later = reuse.get(nd.get("chain_id", n), [])
            seen = bool(sh.get("see")) or any(any(t in sup.get(x, {}).get("type", "") for t in SEEN) for x in b.get("support", []))
            nodes.append({"fid": f"F{len(nodes) + 1:02d}", "node": n, "idx": i, "beat": b["id"], "kind": sh["kind"],
                          "load": load(sh), "gap_type": gap.get("type", ""), "stuck": gap.get("text", ""), "seen": seen,
                          "reused_by": later,
                          "brief": {"takeaway": sh.get("takeaway", ""),
                                    "shape": {k: sh[k] for k in ("kind", "elems", "rels", "vals", "focus") if k in sh},
                                    "terms": sh.get("terms", []) + outline.get("terms", []), "evidence": b.get("support", []),
                                    "after": b["text"], "avoid": ["品牌 logo 和名称", "制作备注", "系统层叫法", "真人昵称头像（打码）"]}})
    return {"version": CHAIN_VERSION, "chain_hash": chain_hash(outline, order), "order": order, "nodes": nodes}


def load_scene(name="wechat"):
    return yaml.safe_load((SCENES / f"{name}.yaml").read_text(encoding="utf-8"))


def score(fn, sc):
    P = sc["points"]
    bins = lambda v, bs: sum(1 for x in bs if v > x)
    S = bins(fn["load"], P["load_bins"])
    G = P["gap"].get(fn["gap_type"], 0)
    E = P["seen"] if fn["seen"] else 0
    R = bins(len(fn["reused_by"]), P["reuse_bins"])
    n = S + G + E + R
    pk = sc["pick"]
    lvl = "必配" if n >= pk["must"]["need"] and S >= pk["must"]["min_S"] else \
          "候选" if n >= pk["candidate"]["need"] and S >= pk["candidate"]["min_S"] else ""
    return dict(fn, S=S, G=G, E=E, R=R, need=n, level=lvl)


def select(fc, sc):
    """场景筛选：从配图链里选出这个场景展示的图。只选，不改配图节点。"""
    pk, order = sc["pick"], fc["order"]
    rows = [score(f, sc) for f in fc["nodes"]]
    rank = lambda r: (-r["need"], -r["R"], -r["G"], -r["S"], -r["E"], r["idx"], r["beat"])   # 同分先看复用、再看缺口
    log, chosen = [], {}
    for r in sorted([r for r in rows if r["level"] == "必配"], key=rank):
        if r["node"] not in chosen or not pk.get("one_per_node", True):
            chosen[r["node"]] = r
        else:
            log.append(f"{r['node']}.{r['beat']} 同节点已有 {chosen[r['node']]['beat']}，不再配")

    def clash():
        seq = sorted(chosen.values(), key=lambda r: r["idx"])
        for a, b in zip(seq, seq[1:]):
            if a["kind"] == b["kind"] and b["idx"] - a["idx"] < pk["near"]:
                return min((a, b), key=lambda r: (r["need"], r["R"], r["G"], r["S"], r["E"], -r["idx"])), "同类连着"
        for k in {r["kind"] for r in seq}:
            same = [r for r in seq if r["kind"] == k]
            if len(same) > pk["max_same"]:
                return min(same, key=lambda r: (r["need"], -r["idx"])), f"{k} 超过 {pk['max_same']} 张"
        return None, ""
    while True:
        r, why = clash()
        if not r: break
        del chosen[r["node"]]; log.append(f"{r['node']}.{r['beat']} 去掉：{why}")
    while True:                                            # 补节奏
        idxs = [-1] + sorted(r["idx"] for r in chosen.values()) + [len(order)]
        added = False
        for lo, hi in zip(idxs, idxs[1:]):
            if hi - lo - 1 <= pk["run"]: continue
            mid = (lo + hi) / 2
            cands = [r for r in rows if lo < r["idx"] < hi and r["level"] and r["node"] not in chosen
                     and all(not (c["kind"] == r["kind"] and abs(c["idx"] - r["idx"]) < pk["near"]) for c in chosen.values())
                     and sum(1 for c in chosen.values() if c["kind"] == r["kind"]) < pk["max_same"]]
            if cands:
                r = min(cands, key=lambda r: (-r["need"], -r["R"], -r["G"], -r["S"], abs(r["idx"] - mid), r["idx"]))
                chosen[r["node"]] = r; added = True
                log.append(f"{r['node']}.{r['beat']} 补节奏：第 {lo + 2}–{hi} 个节点之间没有图")
                break
            log.append(f"第 {lo + 2}–{hi} 个节点之间没有图，但没有候选，不补")
        if not added: break
    picked = sorted(chosen.values(), key=lambda r: r["idx"])
    if len(picked) > pk["warn_over"]:
        log.append(f"共 {len(picked)} 张，超过 {pk['warn_over']} 张，请看一眼是否太密（只提示，不砍）")
    return rows, picked, log


def plan(outline, tech=None, scene="wechat", chain=None):
    """配图链（没有就现算）→ 场景筛选 → 推文配图计划 images.json。"""
    order = outline.get("order") or (tech or {}).get("order") or list(outline["nodes"])
    fc = outline.get("figure_chain")
    stale = bool(fc) and fc.get("chain_hash") != chain_hash(outline, order)
    if not fc or stale:
        fc = build_chain(outline, order, chain)
    sc = load_scene(scene)
    rows, picked, log = select(fc, sc)
    if stale:
        log.insert(0, "认知链改过了，配图链已按新链重算（存进大纲用 plan_images.py chain）")
    beats = {(n, b["id"]): b for n, nd in outline["nodes"].items() for b in nd["beats"]}
    out = []
    for i, r in enumerate(picked):
        iid, tid = f"img{i + 1}", KIND2TYPE[r["kind"]]
        b = beats[(r["node"], r["beat"])]
        d = draft(r["brief"]["shape"] | {"takeaway": r["brief"]["takeaway"]})
        out.append({"id": iid, "fid": r["fid"], "node": r["node"], "beat": r["beat"], "type": tid, "mode": TYPES[tid]["mode"],
                    "stuck": r["stuck"], "slot": f"figures/{iid}.png",
                    "need": {k: r[k] for k in ("load", "S", "G", "E", "R", "need", "level", "gap_type")},
                    "brief": r["brief"], "beat_text": b["text"], "support": b.get("support", []),
                    "data": d, "status": "待出图" if d else "待填数据"})
    table = [{k: r[k] for k in ("fid", "node", "beat", "kind", "load", "S", "G", "E", "R", "need", "level", "stuck")} |
             {"chosen": any(p is r for p in picked)} for r in rows]
    return {"scene": sc["version"], "chain": {"version": fc["version"], "chain_hash": fc["chain_hash"], "nodes": len(fc["nodes"])},
            "count": len(out), "images": out, "score": table, "log": log}


def draft(sh):
    """需求单 → 本 skill 的图数据（能直接映射的几种）。界面图要还原页面，留给出图时填。"""
    k, e, title = sh.get("kind"), sh.get("elems", []), sh.get("takeaway", "")
    if len(title) > 10 and "，" in title:          # 推文图标题两行：在第一个逗号后断开
        title = title.replace("，", "，\n", 1)
    f = sh.get("focus")
    if k == "compare" and len(sh.get("rels", [])) <= 1:
        return {"title": title, "sub": (sh.get("rels") or [""])[0], "rows": [{"k": x, "v": v} for x, v in zip(e, sh.get("vals", [""] * len(e)))],
                "focus": e.index(f) if f in e else None}
    if k == "flow" and not sh.get("rels"):
        return {"title": title, "steps": [{"t": x} for x in e[:-1]] + [{"t": e[-1], "end": True}]}
    if k == "layer":
        names = list(dict.fromkeys(x.split(":")[0] for x in e))
        layers = [{"name": n, "mods": [x.split(":", 1)[1] for x in e if x.split(":")[0] == n]} for n in names]
        fl = next((f"{i}.{l['mods'].index(f.split(':', 1)[1])}" for i, l in enumerate(layers) if f and f.split(":")[0] == l["name"]), None)
        return {"title": title, "layers": layers, "focus": fl, "arrows": False}
    return None


def texts(d):
    if isinstance(d, str): yield d
    elif isinstance(d, dict):
        for v in d.values(): yield from texts(v)
    elif isinstance(d, list):
        for v in d: yield from texts(v)


def check(outline, doc):
    R = []
    def r(c, ok, m): R.append((c, ok, m))
    imgs = doc["images"]
    bad = [i["id"] for i in imgs if i["node"] not in outline["nodes"]
           or not any(b["id"] == i["beat"] for b in outline["nodes"][i["node"]]["beats"])]
    r("P1 每张图对应大纲里的一拍", not bad, "、".join(bad) or f"{len(imgs)} 张都对得上")
    nodes = [i["node"] for i in imgs]
    dup = sorted({x for x in nodes if nodes.count(x) > 1})
    r("P2 每节最多一张图", not dup, "、".join(dup) or "通过")
    r("P3 张数由图需度算出（超过 6 张只提示）", True, f"{len(imgs)} 张" + ("，偏密，看一眼" if len(imgs) > 6 else ""))
    miss = []
    for i in imgs:
        for s in (i.get("data") or {}).get("cites", []):
            if s not in i["support"]:
                miss.append(f"{i['id']} 引了 {s}，这一拍没有")
        if i["mode"] == "auto" and i.get("data") and i["type"] not in ("steps", "flow", "mind") and not i["data"].get("cites") and i["support"] and not i.get("brief"):
            miss.append(f"{i['id']} 没标 cites")
    r("P4 图里的事实来自这一拍的 support", not miss, "；".join(miss) or "通过")
    pos = {n: k for k, n in enumerate(outline.get("order") or list(outline["nodes"]))}
    adj = [f"{a['id']}/{b['id']}" for a, b in zip(imgs, imgs[1:]) if a["type"] == b["type"] and pos.get(b["node"], 99) - pos.get(a["node"], 0) < load_scene()["pick"]["near"]]
    tc = [t for t in TYPES if sum(1 for i in imgs if i["type"] == t) > TYPES[t].get("max", 2)]
    adj += [f"{t} 超过 {TYPES[t].get('max', 2)} 张" for t in tc]
    r("P5 相邻两张不是同一种，同种不超上限", not adj, "、".join(adj) or "通过")
    st = []
    if PERSONA.exists():
        st = ((yaml.safe_load(PERSONA.read_text(encoding="utf-8")).get("voice", {}).get("system_terms") or {}).get("words", []))
    long_, sys_ = [], []
    for i in imgs:
        d, lim = i.get("data") or {}, TYPES[i["type"]]["limits"]
        if len(d.get("title", "")) > lim["title"]: long_.append(f"{i['id']} 标题 {len(d['title'])} 字")
        for t in texts({k: v for k, v in d.items() if k not in ("title", "sub", "answer", "notes", "cites", "image", "boxes", "source", "caption")}):
            if len(t) > lim["cell"]: long_.append(f"{i['id']}「{t[:10]}…」{len(t)} 字")
        sys_ += [f"{i['id']}:{w}" for t in texts(d) for w in st if w.lower() in t.lower()]
    r("P6 字数不超、无系统叫法", not long_ and not sys_, "；".join(long_ + sys_) or "通过")
    fake = [i["id"] for i in imgs if i["mode"] != "auto" and i.get("status") == "已出图" and not (i.get("data") or {}).get("image")]
    pend = [i["id"] for i in imgs if i["mode"] != "auto" and not (i.get("data") or {}).get("image")]
    r("P7 截图类不自己造", not fake, ("待本人提供：" + "、".join(pend)) if pend else "通过")
    BRANDS = ["抖音", "豆包", "微信", "小红书", "快手", "B站", "微博", "DeepSeek", "Kimi", "ChatGPT"]
    bad8 = []
    for i in imgs:
        if i["type"] != "ui" or not i.get("data"): continue
        d = i["data"]; A = d.get("app", {})
        hit = [b for b in BRANDS for t in texts(A) if b.lower() in t.lower()]
        if hit: bad8.append(f"{i['id']} 界面里出现品牌：{'、'.join(sorted(set(hit)))}")
        if A.get("mask") is False: bad8.append(f"{i['id']} 昵称头像没打码")
        marks = {x["mark"] for x in A.get("labels", []) if x.get("mark")} | {r_["mark"] for g in A.get("groups", []) for r_ in g["rows"] if r_.get("mark")}
        if len(marks) != len(d.get("notes", [])): bad8.append(f"{i['id']} 标注 {len(marks)} 个、说明 {len(d.get('notes', []))} 条")
    nb = [i["id"] for i in imgs if any(w in t for t in texts(i.get("data") or {}) for w in ("方案原型", "示意图", "示意"))]
    if nb: bad8.append("图里写了制作备注：" + "、".join(nb))
    r("P8 界面图不带品牌、昵称打码、标注对得上、无制作备注", not bad8, "；".join(bad8) or "通过")
    bad0 = []
    for i in imgs:
        sh = (i.get("brief") or {}).get("shape") or {}
        pool = i.get("beat_text", "") + "".join(outline.get("supports", {}).get(x, {}).get("text", "") for x in i.get("support", []))
        pool = re.sub(r"\s", "", pool)
        for e in sh.get("elems", []):
            w = re.sub(r"[\s「」“”]", "", e.split(":", 1)[-1])
            g = {w[k:k + 2] for k in range(len(w) - 1)} or {w}
            if sum(1 for x in g if x in pool) / len(g) < 0.5:
                bad0.append(f"{i['id']}「{e}」")
    r("P0 需求单里的元素都出自这一拍的材料", not bad0, "找不到：" + "、".join(bad0) if bad0 else "通过")
    return R


def slots(doc):
    """写作要照抄进稿子的配图位注释：说明 | 图片文件 | 图注。说明给编辑看，图注（出处）排在图下方。"""
    for i in doc["images"]:
        br = i.get("brief")
        desc = br["takeaway"] if isinstance(br, dict) and br.get("takeaway") else (i.get("data") or {}).get("title", i["beat_text"]).replace("\n", "")
        parts = [desc, i.get("slot", f"figures/{i['id']}.png")] + ([i["caption"]] if i.get("caption") else [])
        yield i, "<!-- 配图：" + " | ".join(parts) + " -->"


def main():
    a = sys.argv[1:]
    chain = None
    if "--chain" in a:                        # 认知链 chain.json：用它的 introduces / uses 算复用
        k = a.index("--chain"); chain = json.loads(Path(a[k + 1]).read_text(encoding="utf-8")); del a[k:k + 2]
    if a[0] == "chain":                       # plan_images.py chain outline.json [techniques.json] -o outline.json  把配图链存进大纲
        outline = json.loads(Path(a[1]).read_text(encoding="utf-8"))
        tech = json.loads(Path(a[2]).read_text(encoding="utf-8")) if len(a) > 2 and a[2] != "-o" else None
        order = outline.get("order") or (tech or {}).get("order") or list(outline["nodes"])
        outline["order"] = order
        outline["figure_chain"] = build_chain(outline, order, chain)
        Path(a[a.index("-o") + 1]).write_text(json.dumps(outline, ensure_ascii=False, indent=1), encoding="utf-8")
        fc = outline["figure_chain"]
        print(f"配图链 {fc['version']}：{len(fc['nodes'])} 个配图节点，认知链指纹 {fc['chain_hash']}")
        for f in fc["nodes"]:
            print(f"{f['fid']} {f['node']}.{f['beat']} {f['kind']} 载荷 {f['load']} 后面 {len(f['reused_by'])} 个节点用到")
        return
    if a[0] == "vote":                        # plan_images.py vote outline.json shapes-1.json shapes-2.json shapes-3.json -o outline.voted.json
        o = vote(json.loads(Path(a[1]).read_text(encoding="utf-8")),
                 [json.loads(Path(f).read_text(encoding="utf-8")) for f in a[2:a.index("-o")]])
        Path(a[a.index("-o") + 1]).write_text(json.dumps(o, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    if a[0] == "slots":
        for i, line in slots(json.loads(Path(a[1]).read_text(encoding="utf-8"))):
            print(f"# {i['id']} 放在 {i['node']}.{i['beat']} 这一拍之后（解决：{i.get('stuck') or '—'}）\n{line}")
        return
    outline = json.loads(Path(a[1]).read_text(encoding="utf-8"))
    if a[0] == "plan":
        tech = json.loads(Path(a[2]).read_text(encoding="utf-8")) if len(a) > 2 and a[2] != "-o" else None
        doc = plan(outline, tech, chain=chain)
        Path(a[a.index("-o") + 1]).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"场景标准 {doc['scene']} · 配图链 {doc['chain']['nodes']} 个节点（{doc['chain']['chain_hash']}）")
        print("| 配图节点 | 节点.拍 | 形状 | 载荷 | S | G | E | R | 图需度 | 级别 | 选中 | 读者卡点 |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for t in doc["score"]:
            print(f"| {t['fid']} | {t['node']}.{t['beat']} | {t['kind']} | {t['load']} | {t['S']} | {t['G']} | {t['E']} | {t['R']} | {t['need']} | {t['level'] or '—'} | {'✓' if t['chosen'] else ''} | {t['stuck']} |")
        for l in doc["log"]: print("· " + l)
        for i in doc["images"]:
            print(f"{i['id']} {i['node']}.{i['beat']} {TYPES[i['type']]['name']} 图需度 {i['need']['need']}（{i['need']['level']}）{i['status']}")
        return
    doc = json.loads(Path(a[2]).read_text(encoding="utf-8"))
    res = check(outline, doc)
    for c, ok, m in res: print(("✓ " if ok else "✗ ") + c + "：" + m)
    sys.exit(0 if all(ok for _, ok, _ in res) else 1)


if __name__ == "__main__":
    main()
