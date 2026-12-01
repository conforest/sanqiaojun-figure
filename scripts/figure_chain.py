"""配图链引擎（v0.1）。

只读认知链引擎的产物（chain.json 读者模型 + outline.json 的拍和信源），不改它们。
同一份读者模型 + 同一份标注 → 同一条配图链。

    figure_chain.py skeleton chain.json outline.json            # 列出该有哪些配图节点（规则算出），给标注用
    figure_chain.py build chain.json outline.json notes.json -o figure_chain.json [--md storyboard.md]

规则见 docs/figure-chain-engine.md 第三到五节、四½。
"""
import argparse, hashlib, json, re, sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent)); import brief as BRIEF

HERE = Path(__file__).resolve().parent.parent
FORMS = yaml.safe_load(open(HERE / "catalog/forms.yaml"))["forms"]
RENDER = yaml.safe_load(open(HERE / "catalog/renderers.yaml"))["renderers"]
ROLES = ("subject", "text", "data", "relation", "icon", "scene", "annotation")
ROLE_ZH = {"subject": "主体", "text": "文字", "data": "数据", "relation": "关系", "icon": "图标", "scene": "场景", "annotation": "标注"}
CARRY = ("subject", "text", "data", "relation")   # 承载信息、必须可追溯的元素
VERSION = "figure-chain-engine-v0.1"


def _norm(t):
    return re.sub(r"[\s「」“”『』（）()，。、；：:→?？！!…\-|/·]", "", t)


def overlap(content, source):
    """content 的二字组有多少能在 source 里找到。"""
    c, s = _norm(content), _norm(source)
    g = {c[k:k + 2] for k in range(len(c) - 1)} or {c}
    return sum(1 for x in g if x in s) / len(g) if c else 0


def fingerprint(chain, outline):
    """读者模型指纹（K5）。认知链或信源改了，指纹就变，配图链要重算。"""
    raw = json.dumps([chain["topic"], chain["core_question"], chain["misconceptions"], chain["probes"],
                      [[n["id"], n["judgment"], n["breaks"], n["uses"], n["introduces"]] for n in chain["nodes"]],
                      outline["order"], {k: [[b["id"], b.get("closes"), b.get("support")] for b in v["beats"]]
                                         for k, v in outline["nodes"].items()},
                      outline["supports"]], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


class Model:
    """把 chain.json + outline.json 读成配图链要用的查询。"""

    def __init__(self, chain, outline):
        self.c, self.o = chain, outline
        self.order = outline["order"]
        self.cn = {n["id"]: n for n in chain["nodes"]}
        self.m = {m["id"]: m for m in chain["misconceptions"]}
        self.p = {p["id"]: p for p in chain["probes"]}
        self.of = {}                                     # 认知节点 → 文章里对应的大纲节点（按文章顺序）
        for k in self.order:
            self.of.setdefault(outline["nodes"][k]["chain_id"], []).append(k)

    def pos(self, nid):
        return self.order.index(self.of[nid][0])

    def beat(self, nid, gap_type=None, last=False):
        """在认知节点对应的大纲节点里找锚点拍：关闭某类缺口的第一拍；没有就取最后一拍。"""
        keys = self.of[nid]
        if gap_type:
            for k in keys:
                nd = self.o["nodes"][k]
                gt = {g["id"]: g["type"] for g in nd["gaps"]}
                for b in nd["beats"]:
                    if gt.get(b.get("closes")) == gap_type:
                        return k, b["id"]
        k = keys[-1] if last or gap_type else keys[0]
        return k, self.o["nodes"][k]["beats"][-1 if (last or gap_type) else 0]["id"]

    def supports_of(self, nid):
        ids = []
        for k in self.of[nid]:
            for b in self.o["nodes"][k]["beats"]:
                ids += [s for s in b.get("support", []) if s not in ids]
        return ids

    def text(self, ref):
        """一个出处编号对应的原文。"""
        if ref in self.o["supports"]: return self.o["supports"][ref]["text"]
        if ref in self.m: return self.m[ref]["text"]
        if ref in self.p: return self.p[ref]["question"] + self.p[ref]["answer"]
        if ref in self.cn: return self.cn[ref]["judgment"] + self.cn[ref]["new_step"]
        if ref == "topic": return self.c["topic"]
        if ref == "core": return self.c["core_question"]
        if ref == "reader": return self.c["reader"]["profile"] + self.c["reader"]["job"]
        if ref.startswith("term:"):
            t = ref[5:]
            ok = any(t in n["introduces"] + n["uses"] for n in self.c["nodes"]) or t in self.c["reader"]["concepts"]
            return t if ok else None
        if ref.startswith("beat:"):
            k, b = ref[5:].split(".")
            return next((x["text"] for x in self.o["nodes"].get(k, {}).get("beats", []) if x["id"] == b), None)
        return None


def skeleton(md):
    """规则生成配图节点（第三节）。只放能算出来的字段；需求类型、形式、元素留给标注。"""
    c, out = md.c, []
    first = md.order[0]
    out.append({"key": "open", "source": {"kind": "开场"}, "chain_node": md.o["nodes"][first]["chain_id"],
                "need": {"reader_before": c["topic"], "after_seeing": c["core_question"], "need_type": "情绪",
                         "facts": [], "terms": []}})
    # 每个误解一个节点；被同一个认知节点第一次拆掉的误解合并（同一个判断）
    groups = {}
    for mid in md.m:
        br = [n["id"] for n in c["nodes"] if mid in n["breaks"]]
        if not br:
            continue
        nid = min(br, key=md.pos)
        groups.setdefault(nid, []).append(mid)
    for nid, ms in groups.items():
        n = md.cn[nid]
        out.append({"key": "M:" + "+".join(ms), "source": {"kind": "误解", "misconceptions": ms},
                    "chain_node": nid,
                    "need": {"reader_before": [md.m[x]["text"] for x in ms], "after_seeing": n["judgment"],
                             "need_type": None, "facts": md.supports_of(nid), "terms": n["introduces"] + n["uses"]}})
    # 核心探针、变体探针各一个记忆节点，放在它依赖的最后一个认知节点
    for p in c["probes"]:
        if p["type"] in ("core", "variant"):
            nid = max(p["needs"], key=md.pos)
            out.append({"key": "P:" + p["id"], "source": {"kind": "探针", "probe": p["id"]}, "chain_node": nid,
                        "need": {"reader_before": p["question"], "after_seeing": p["answer"], "need_type": "记忆",
                                 "facts": [], "terms": md.cn[nid]["introduces"]}})
    # 收尾：行动探针合成一张带走的清单
    acts = [p for p in c["probes"] if p["type"] == "act"]
    last = md.o["nodes"][md.order[-1]]["chain_id"]
    out.append({"key": "close", "source": {"kind": "收尾", "probes": [p["id"] for p in acts]}, "chain_node": last,
                "need": {"reader_before": c["core_question"],
                         "after_seeing": "；".join(p["question"] + p["answer"].split("。")[0] for p in acts),
                         "need_type": "记忆", "facts": [], "terms": []}})
    return out


def anchor(md, fn):
    nid, kind, nt = fn["chain_node"], fn["source"]["kind"], fn["need"]["need_type"]
    if kind == "开场":
        return md.order[0], md.o["nodes"][md.order[0]]["beats"][0]["id"]
    if kind == "误解":
        return md.beat(nid, {"理解": "M", "证据": "J"}.get(nt, "M"))
    return md.beat(nid, last=True)


def load(els):
    return sum(1 for e in els if e["role"] in ("subject", "text", "data")) + sum(1 for e in els if e["role"] == "relation")


def build(chain, outline, notes):
    md = Model(chain, outline)
    sk = skeleton(md)
    errs, warns = [], []
    nodes = []
    for fn in sk:
        note = notes.get(fn["key"])
        if note is None:
            errs.append(f"{fn['key']}: 没有标注（need_type / form / elements）")
            continue
        if fn["need"]["need_type"] is None:
            fn["need"]["need_type"] = note.get("need_type")
            if fn["need"]["need_type"] not in ("理解", "证据"):
                errs.append(f"{fn['key']}: 误解节点的 need_type 只能是 理解 / 证据")
        fn["anchor"] = dict(zip(("node", "beat"), anchor(md, fn)))
        fn["need"]["must_see"] = note.get("must_see", "")
        if note.get("brief"):   # 预设字段（作图用）：一句话结论、主角、佐证。写需求时一起填，这里按 catalog/poster_brief.yaml 自检
            fn["need"]["brief"] = note["brief"]
            errs += [f"{fn['key']}: {e.split(' ', 1)[1]}" for e in BRIEF.check(fn["key"], note["brief"])]
        if note.get("facts_extra"):
            fn["need"]["facts"] += [s for s in note["facts_extra"] if s not in fn["need"]["facts"]]
        form, els = note.get("form"), note.get("elements", [])
        fn["form"] = {"suggest": form, "renderer": RENDER.get(form, {}).get("skill"),
                      "ready": RENDER.get(form, {}).get("ready", False)}
        fn["elements"] = els
        fn["load"] = load(els)
        fn["avoid"] = ["品牌 logo 和名称", "制作备注", "系统层叫法", "真人昵称头像"]
        k = fn["key"]
        # 元素层校验
        if form not in FORMS:
            errs.append(f"{k}: 形式「{form}」不在类型目录里")
        elif fn["need"]["need_type"] not in FORMS[form]["fits"]:
            warns.append(f"{k}: 形式「{form}」一般不用于{fn['need']['need_type']}类需求")
        foc = [e for e in els if e.get("emphasis") == "焦点"]
        if len(foc) != 1:
            errs.append(f"{k}: 焦点元素要恰好 1 个，现在 {len(foc)} 个")
        txt = sum(len(_norm(e["content"])) for e in els if e["role"] in CARRY)
        if form in FORMS and txt > FORMS[form]["max_text"]:
            errs.append(f"{k}: 图上文字 {txt} 字，超过「{form}」上限 {FORMS[form]['max_text']}")
        for i, e in enumerate(els):
            if e["role"] not in ROLES:
                errs.append(f"{k}#{i}: 角色「{e['role']}」不认识")
            if e["role"] in ("subject", "data") and "：" in e["content"]:
                errs.append(f"{k}#{i}「{e['content']}」: 一个元素只放一件事，对象和取值拆成主体 + 数据（数据用 of 指向主体）")
            if "of" in e and not (isinstance(e["of"], int) and 0 <= e["of"] < len(els) and els[e["of"]]["role"] == "subject"):
                errs.append(f"{k}#{i}: of 要指向一个主体元素")
            if e["role"] in ("icon", "annotation"):
                if not isinstance(e.get("on"), int) or not 0 <= e["on"] < len(els):
                    errs.append(f"{k}#{i}: 图标、标注要用 on 指向它标的那个元素")
                continue
            refs = e.get("source") or []
            src = [md.text(r) for r in refs]
            if not refs or None in src:
                errs.append(f"{k}#{i}「{e['content']}」: 出处 {refs} 找不到")
                continue
            if e["role"] in CARRY:
                ov = overlap(e["content"], "".join(src))
                if ov < 0.4:
                    errs.append(f"{k}#{i}「{e['content']}」: 和出处原文重合 {ov:.0%}，追溯不到（K3）")
        if not fn["form"]["ready"]:
            warns.append(f"{k}: 「{form}」暂无作图 skill，节点保留，暂不能出图")
        nodes.append(fn)
    # 文章顺序：锚点大纲节点 → 拍 → 类型（开场在前，收尾在后）
    rank = {"开场": 0, "误解": 1, "探针": 2, "收尾": 3}
    nodes.sort(key=lambda f: (md.order.index(f["anchor"]["node"]),
                              [b["id"] for b in outline["nodes"][f["anchor"]["node"]]["beats"]].index(f["anchor"]["beat"]),
                              rank[f["source"]["kind"]]))
    for i, f in enumerate(nodes, 1):
        f["fid"] = f"F{i:02d}"
    # K1 覆盖：每个误解、每道核心 / 变体探针都有节点；行动探针进收尾
    got_m = {m for f in nodes for m in f["source"].get("misconceptions", [])}
    for mid in md.m:
        if mid not in got_m:
            errs.append(f"K1: 误解 {mid} 没有配图节点（没有认知节点拆掉它）")
    got_p = {f["source"].get("probe") for f in nodes} | {p for f in nodes for p in f["source"].get("probes", [])}
    for pid in md.p:
        if pid not in got_p:
            errs.append(f"K1: 探针 {pid} 没有配图节点")
    # K9 每个认知节点是否有配图节点（只提示：没有也可能合理）
    bare = [n for n in md.cn if n not in {f["chain_node"] for f in nodes}]
    if bare:
        warns.append(f"K9: 这些认知节点没有配图节点：{bare}")
    # K3 信源：facts 都在信源表里；待核实的标出来
    for f in nodes:
        for s in f["need"]["facts"]:
            sup = outline["supports"].get(s)
            if sup is None:
                errs.append(f"K3: {f['fid']} 的事实 {s} 不在信源表里")
            elif sup["type"] == "待核实":
                warns.append(f"K3: {f['fid']} 用到待核实信源 {s}")
    fc = {"version": VERSION, "fingerprint": fingerprint(chain, outline), "nodes": nodes,
          "probe_needs": {p["id"]: p["needs"] for p in chain["probes"]},
          "check": {"errors": errs, "warnings": warns}}
    return fc


def storyboard(fc, md):
    """配图链单独看：一页一张，就是 PPT 页序 / 视频分镜稿。"""
    L = [f"# 配图链 · 分镜稿", "", f"选题：{md.c['core_question']}", "",
         f"{len(fc['nodes'])} 个配图节点，按文章顺序。引擎 {fc['version']}，读者模型指纹 `{fc['fingerprint']}`。", ""]
    for f in fc["nodes"]:
        n = f["need"]
        rb = n["reader_before"] if isinstance(n["reader_before"], str) else " / ".join(n["reader_before"])
        src = f["source"]
        tag = {"开场": "开场", "误解": "拆 " + "、".join(src.get("misconceptions", [])),
               "探针": "答 " + str(src.get("probe")), "收尾": "收尾 " + "、".join(src.get("probes", []))}[src["kind"]]
        bt = next(b["text"] for b in md.o["nodes"][f["anchor"]["node"]]["beats"] if b["id"] == f["anchor"]["beat"])
        L += [f"## {f['fid']} · {n['need_type']} · {f['form']['suggest']}", "",
              f"- 来源：{tag}（认知节点 {f['chain_node']}）",
              f"- 放在：「{bt[:28]}…」这一拍之后",
              f"- 读者此刻：{rb}",
              f"- 要看到：{n['must_see']}",
              f"- 看完得出：{n['after_seeing']}",
              f"- 事实出处：{'、'.join(n['facts']) or '无'}；载荷 {f['load']}",
              f"- 作图：{f['form']['renderer'] or '暂无 skill'}", "",
              "| 元素 | 内容 | 出处 | 焦点 |", "| --- | --- | --- | --- |"]
        for e in f["elements"]:
            s = "、".join(e.get("source", [])) if e.get("source") else "标在「" + f["elements"][e["on"]]["content"] + "」上"
            if "of" in e:
                e = dict(e, content=f["elements"][e["of"]]["content"] + " → " + e["content"])
            L.append(f"| {ROLE_ZH[e['role']]} | {e['content']} | {s} | {'●' if e.get('emphasis') == '焦点' else ''} |")
        L.append("")
    ck = fc["check"]
    L += ["## 校验", "", f"错误 {len(ck['errors'])} 条，提示 {len(ck['warnings'])} 条。", ""]
    L += [f"- ✗ {x}" for x in ck["errors"]] + [f"- ! {x}" for x in ck["warnings"]]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("skeleton"); a.add_argument("chain"); a.add_argument("outline")
    b = sub.add_parser("build"); b.add_argument("chain"); b.add_argument("outline"); b.add_argument("notes")
    b.add_argument("-o", required=True); b.add_argument("--md")
    x = ap.parse_args()
    chain, outline = json.load(open(x.chain)), json.load(open(x.outline))
    md = Model(chain, outline)
    if x.cmd == "skeleton":
        for f in skeleton(md):
            print(json.dumps({"key": f["key"], "chain_node": f["chain_node"], "need_type": f["need"]["need_type"],
                              "after_seeing": f["need"]["after_seeing"], "facts": f["need"]["facts"]}, ensure_ascii=False))
        return
    fc = build(chain, outline, json.load(open(x.notes)))
    json.dump(fc, open(x.o, "w"), ensure_ascii=False, indent=1)
    if x.md:
        open(x.md, "w").write(storyboard(fc, md))
    ck = fc["check"]
    print(f"{len(fc['nodes'])} 个配图节点；错误 {len(ck['errors'])}，提示 {len(ck['warnings'])}")
    for e in ck["errors"]: print("✗", e)
    for w in ck["warnings"]: print("!", w)
    sys.exit(1 if ck["errors"] else 0)


if __name__ == "__main__":
    main()
