#!/usr/bin/env python3
"""配图规划：从大纲和手法表算出哪几拍配图、配什么图，再检查。

  python3 plan_images.py plan  <outline.json> [techniques.json] -o images.json   按图需度选图，打印评分表（规则 docs/figure-need.md）
  python3 plan_images.py check <outline.json> images.json
  python3 plan_images.py vote  <outline.json> shapes-1.json shapes-2.json shapes-3.json -o outline.voted.json   三份独立标注投票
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
GAP = {"M": 2, "J": 1, "I": 0}
SEEN = ("验证", "说明性示例")            # 这些 support 类型 = 读者要亲眼看到
NEAR, RUN, MAX_SAME = 2, 3, 2            # 同类相隔 < 2 节点算连着；> 3 个节点没图就补；同类最多 2 张


UI_CUE = re.compile("打开|点开|找到|进入|页面|界面|屏幕")   # 界面图的硬条件：这一拍明确让读者去看某个屏幕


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


def need(outline, node, b):
    sh = b["shape"] = cue(b.get("shape"), b["text"])
    ld = load(sh)
    S = 0 if sh.get("kind", "none") == "none" else (0 if ld <= 3 else 1 if ld <= 5 else 2 if ld <= 8 else 3)
    gap = next((g for g in outline["nodes"][node].get("gaps", []) if g["id"] == b.get("closes")), {})
    G = GAP.get(gap.get("type"), 0)
    sup = outline.get("supports", {})
    E = 1 if sh.get("see") or any(any(t in sup.get(x, {}).get("type", "") for t in SEEN) for x in b.get("support", [])) else 0
    return {"load": ld, "S": S, "G": G, "E": E, "need": S + G + E, "gap": gap.get("text", ""), "gap_type": gap.get("type", "")}


def score_all(outline, order):
    rows = []
    for i, node in enumerate(order):
        for b in outline["nodes"][node]["beats"]:
            n = need(outline, node, b)
            lvl = "必配" if n["need"] >= 4 and n["S"] >= 1 else "候选" if n["need"] == 3 and n["S"] >= 1 else ""
            rows.append(dict(n, node=node, idx=i, beat=b["id"], kind=(b.get("shape") or {}).get("kind", "none"), level=lvl, b=b))
    return rows


def plan(outline, tech=None):
    """按图需度选图，同一份大纲每次结果一样。规则见 docs/figure-need.md。tech 已不用，留着兼容旧命令。"""
    order = (tech or {}).get("order") or list(outline["nodes"])
    rows = score_all(outline, order)
    rank = lambda r: (-r["need"], -r["S"], -r["E"], r["idx"], r["beat"])
    log = []
    chosen = {}                                            # 规则 2：每个节点留一拍
    for r in sorted([r for r in rows if r["level"] == "必配"], key=rank):
        if r["node"] not in chosen:
            chosen[r["node"]] = r
        else:
            log.append(f"{r['node']}.{r['beat']} 同节点已有 {chosen[r['node']]['beat']}，不再配")
    def clash():                                           # 规则 3、4
        seq = sorted(chosen.values(), key=lambda r: r["idx"])
        for a, b in zip(seq, seq[1:]):
            if a["kind"] == b["kind"] and b["idx"] - a["idx"] < NEAR:
                return min((a, b), key=lambda r: (r["need"], r["S"], r["G"], r["E"], -r["idx"])), "同类连着"
        for k in {r["kind"] for r in seq}:
            same = [r for r in seq if r["kind"] == k]
            if len(same) > MAX_SAME:
                return min(same, key=lambda r: (r["need"], -r["idx"])), f"{k} 超过 {MAX_SAME} 张"
        return None, ""
    while True:
        r, why = clash()
        if not r: break
        del chosen[r["node"]]; log.append(f"{r['node']}.{r['beat']} 去掉：{why}")
    while True:                                            # 规则 5：补节奏
        idxs = [-1] + sorted(r["idx"] for r in chosen.values()) + [len(order)]
        added = False
        for lo, hi in zip(idxs, idxs[1:]):
            if hi - lo - 1 <= RUN: continue
            mid = (lo + hi) / 2
            cands = [r for r in rows if lo < r["idx"] < hi and r["level"] in ("必配", "候选") and r["node"] not in chosen]
            cands = [r for r in cands if all(not (c["kind"] == r["kind"] and abs(c["idx"] - r["idx"]) < NEAR) for c in chosen.values())
                     and sum(1 for c in chosen.values() if c["kind"] == r["kind"]) < MAX_SAME]
            if cands:
                r = min(cands, key=lambda r: (-r["need"], -r["S"], -r["G"], abs(r["idx"] - mid), r["idx"]))
                chosen[r["node"]] = r; added = True
                log.append(f"{r['node']}.{r['beat']} 补节奏：第 {lo + 2}–{hi} 个节点之间没有图")
                break
            log.append(f"第 {lo + 2}–{hi} 个节点之间没有图，但没有候选，不补")
        if not added: break
    out = []
    terms = outline.get("terms", [])
    for i, r in enumerate(sorted(chosen.values(), key=lambda r: r["idx"])):
        b, sh, iid = r["b"], r["b"]["shape"], f"img{i + 1}"
        tid = KIND2TYPE[sh["kind"]]
        out.append({"id": iid, "node": r["node"], "beat": r["beat"], "type": tid, "mode": TYPES[tid]["mode"],
                    "stuck": r["gap"], "slot": f"figures/{iid}.png",
                    "need": {k: r[k] for k in ("load", "S", "G", "E", "need")} | {"level": r["level"], "gap_type": r["gap_type"]},
                    "brief": {"takeaway": sh.get("takeaway", ""), "shape": {k: sh[k] for k in ("kind", "elems", "rels", "vals", "focus") if k in sh},
                              "terms": sh.get("terms", []) + terms, "evidence": b.get("support", []),
                              "after": b["text"], "avoid": ["品牌 logo 和名称", "制作备注", "系统层叫法", "真人昵称头像（打码）"]},
                    "beat_text": b["text"], "support": b.get("support", []),
                    "data": draft(sh), "status": "待出图" if draft(sh) else "待填数据"})
    if len(out) > 6:
        log.append(f"共 {len(out)} 张，超过 6 张，请看一眼是否太密（只提示，不砍）")
    table = [{k: r[k] for k in ("node", "beat", "kind", "load", "S", "G", "E", "need", "level", "gap")} |
             {"chosen": r["node"] in chosen and chosen[r["node"]] is r} for r in rows]
    return {"rule": "docs/figure-need.md", "count": len(out), "images": out, "score": table, "log": log}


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
    pos = {n: k for k, n in enumerate(outline["nodes"])}
    adj = [f"{a['id']}/{b['id']}" for a, b in zip(imgs, imgs[1:]) if a["type"] == b["type"] and pos.get(b["node"], 99) - pos.get(a["node"], 0) < NEAR]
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
        doc = plan(outline, tech)
        Path(a[a.index("-o") + 1]).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        print("| 节点.拍 | 形状 | 载荷 | S | G | E | 图需度 | 级别 | 选中 | 读者卡点 |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for t in doc["score"]:
            print(f"| {t['node']}.{t['beat']} | {t['kind']} | {t['load']} | {t['S']} | {t['G']} | {t['E']} | {t['need']} | {t['level'] or '—'} | {'✓' if t['chosen'] else ''} | {t['gap']} |")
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
