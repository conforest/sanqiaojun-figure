#!/usr/bin/env python3
"""配图规划：从大纲和手法表算出哪几拍配图、配什么图，再检查。

  python3 plan_images.py plan  <outline.json> <techniques.json> -o images.json
  python3 plan_images.py check <outline.json> images.json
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


def plan(outline, tech):
    order = tech["order"]
    cands = []
    for p in tech["plan"]:
        t = BY_TECH.get(p.get("technique"))
        if t and p["unit"] not in ("open", "close", "bridge"):
            cands.append((p["node"], p["unit"], t["id"], p["technique"]))
    for node, nd in outline["nodes"].items():            # 大纲里点名的图（figure: arch/mind/...）优先级最高
        for b in nd["beats"]:
            if b.get("figure") in TYPES:
                cands.insert(0, (node, b["id"], b["figure"], "大纲指定"))
    per = {}
    for node, beat, tid, h in cands:          # 每节的候选，按优先级排
        per.setdefault(node, []).append((beat, tid, h))
    for v in per.values():
        v.sort(key=lambda x: (x[2] != "大纲指定", -TYPES[x[1]]["priority"]))
    n = len(order)
    target = max(3, min(6, math.ceil(n / 2.5)))
    chosen = {}                               # node -> (beat, tid, h)；P2 每节一张
    ranked = sorted(per, key=lambda k: (per[k][0][2] != "大纲指定", -TYPES[per[k][0][1]]["priority"]))

    def neighbors_ok(node, tid):              # P5 按全文顺序，相邻两张不同类
        seq = sorted(list(chosen) + [node], key=order.index)
        k = seq.index(node)
        return all(chosen[seq[m]][1] != tid for m in (k - 1, k + 1) if 0 <= m < len(seq) and seq[m] != node)

    for node in ranked:
        if len(chosen) >= target:
            break
        for beat, tid, h in per[node]:
            used = sum(1 for v in chosen.values() if v[1] == tid)
            if neighbors_ok(node, tid) and used < TYPES[tid].get("max", 2):
                chosen[node] = (beat, tid, h)
                break
    picked = sorted((order.index(k), k) + v for k, v in chosen.items())
    out = []
    for i, (_, node, beat, tid, h) in enumerate(picked):
        nd = outline["nodes"][node]
        b = next(x for x in nd["beats"] if x["id"] == beat)
        gap = next((g["text"] for g in nd.get("gaps", []) if g["id"] == b.get("closes")), "")
        out.append({"id": f"img{i+1}", "node": node, "beat": beat, "type": tid, "from_technique": h,
                    "mode": TYPES[tid]["mode"], "stuck": gap, "slot": f"figures/img{i+1}.png",
                    "beat_text": b["text"], "support": b.get("support", []),
                    "data": None, "status": "待填数据" if TYPES[tid]["mode"] == "auto" else "待本人提供截图"})
    return {"target": target, "images": out}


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
    r("P3 张数 3 到 6", 3 <= len(imgs) <= 6, f"{len(imgs)} 张")
    miss = []
    for i in imgs:
        for s in (i.get("data") or {}).get("cites", []):
            if s not in i["support"]:
                miss.append(f"{i['id']} 引了 {s}，这一拍没有")
        if i["mode"] == "auto" and i.get("data") and i["type"] not in ("steps", "flow", "mind") and not i["data"].get("cites") and i["support"]:
            miss.append(f"{i['id']} 没标 cites")
    r("P4 图里的事实来自这一拍的 support", not miss, "；".join(miss) or "通过")
    adj = [f"{a['id']}/{b['id']}" for a, b in zip(imgs, imgs[1:]) if a["type"] == b["type"]]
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
    return R


def slots(doc):
    """写作要照抄进稿子的配图位注释：说明 | 图片文件 | 图注。说明给编辑看，图注（出处）排在图下方。"""
    for i in doc["images"]:
        desc = i.get("brief") or (i.get("data") or {}).get("title", i["beat_text"]).replace("\n", "")
        parts = [desc, i.get("slot", f"figures/{i['id']}.png")] + ([i["caption"]] if i.get("caption") else [])
        yield i, "<!-- 配图：" + " | ".join(parts) + " -->"


def main():
    a = sys.argv[1:]
    if a[0] == "slots":
        for i, line in slots(json.loads(Path(a[1]).read_text(encoding="utf-8"))):
            print(f"# {i['id']} 放在 {i['node']}.{i['beat']} 这一拍之后（解决：{i.get('stuck') or '—'}）\n{line}")
        return
    outline = json.loads(Path(a[1]).read_text(encoding="utf-8"))
    if a[0] == "plan":
        doc = plan(outline, json.loads(Path(a[2]).read_text(encoding="utf-8")))
        Path(a[a.index("-o") + 1]).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        for i in doc["images"]:
            print(f"{i['id']} {i['node']}.{i['beat']} {TYPES[i['type']]['name']}（{i['from_technique']}）{i['status']}")
        return
    doc = json.loads(Path(a[2]).read_text(encoding="utf-8"))
    res = check(outline, doc)
    for c, ok, m in res: print(("✓ " if ok else "✗ ") + c + "：" + m)
    sys.exit(0 if all(ok for _, ok, _ in res) else 1)


if __name__ == "__main__":
    main()
