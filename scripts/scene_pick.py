"""场景筛选 v2：从配图链里挑出这个场景要展示的配图节点。只选，不改节点。

    scene_pick.py figure_chain.json chain.json outline.json [--scene wechat-v2] [-o picks.json]
"""
import argparse, json
from pathlib import Path
import yaml

HERE = Path(__file__).resolve().parent.parent


def reuse(chain, order_pos):
    """认知节点引入的概念，被文章里排在它后面的几个认知节点用到。"""
    out = {}
    for n in chain["nodes"]:
        later = [m["id"] for m in chain["nodes"] if order_pos(m["id"]) > order_pos(n["id"])
                 and set(m["uses"]) & set(n["introduces"])]
        out[n["id"]] = later
    return out


def pick(fc, chain, outline, sc):
    P, pk = sc["points"], sc["pick"]
    order = outline["order"]
    first = {}
    for i, k in enumerate(order):
        first.setdefault(outline["nodes"][k]["chain_id"], i)
    ru = reuse(chain, lambda nid: first[nid])
    bins = lambda v, bs: sum(1 for x in bs if v > x)
    rows = []
    for f in fc["nodes"]:
        nt = f["need"]["need_type"]
        S = bins(f["load"], P["load_bins"])
        G = P["need_type"][nt]
        seen = nt == "证据" or any(outline["supports"].get(x, {}).get("type", "").startswith(tuple(P["seen_types"]))
                                   for x in f["need"]["facts"])
        E = P["seen"] if seen else 0
        T = P["probe"] if f["source"]["kind"] in ("探针", "收尾") else 0
        R = bins(len(ru[f["chain_node"]]), P["reuse_bins"])
        n = S + G + E + R + T
        lvl = "必配" if n >= pk["must"]["need"] and S >= pk["must"]["min_S"] else \
              "候选" if n >= pk["candidate"]["need"] and S >= pk["candidate"]["min_S"] else ""
        rows.append({"fid": f["fid"], "node": f["anchor"]["node"], "beat": f["anchor"]["beat"],
                     "idx": order.index(f["anchor"]["node"]), "form": f["form"]["suggest"],
                     "need_type": nt, "load": f["load"], "S": S, "G": G, "E": E, "R": R, "T": T, "need": n,
                     "level": lvl, "ready": f["form"]["ready"]})
    log = []
    pool = [r for r in rows if r["ready"] or not pk.get("skip_not_ready")]
    for r in rows:
        if r not in pool and r["level"]:
            log.append(f"{r['fid']} {r['form']} 得分{r['need']}（{r['level']}），暂不能出图，不选")
    rank = lambda r: (-r["need"], -r["R"], -r["G"], -r["S"], -r["E"], r["idx"], r["fid"])
    chosen = {}
    for r in sorted([r for r in pool if r["level"] == "必配"], key=rank):
        if r["node"] in chosen:
            log.append(f"{r['fid']} 同一节已有 {chosen[r['node']]['fid']}，不再配")
        else:
            chosen[r["node"]] = r

    def clash():
        seq = sorted(chosen.values(), key=lambda r: r["idx"])
        for a, b in zip(seq, seq[1:]):
            if a["form"] == b["form"] and b["idx"] - a["idx"] < pk["near"]:
                return min((a, b), key=lambda r: (r["need"], r["R"], r["G"], r["S"], r["E"], -r["idx"])), "同类连着"
        for k in {r["form"] for r in seq}:
            same = [r for r in seq if r["form"] == k]
            if len(same) > pk["max_same"]:
                return min(same, key=lambda r: (r["need"], r["R"], r["G"], -r["idx"])), f"{k} 超过 {pk['max_same']} 张"
        return None, ""
    while True:
        r, why = clash()
        if not r: break
        del chosen[r["node"]]; log.append(f"{r['fid']} 去掉：{why}")
    while True:
        idxs = [-1] + sorted(r["idx"] for r in chosen.values()) + [len(order)]
        added = False
        for lo, hi in zip(idxs, idxs[1:]):
            if hi - lo - 1 <= pk["run"]: continue
            mid = (lo + hi) / 2
            cands = [r for r in pool if lo < r["idx"] < hi and r["level"] and r["node"] not in chosen
                     and all(not (c["form"] == r["form"] and abs(c["idx"] - r["idx"]) < pk["near"]) for c in chosen.values())
                     and sum(1 for c in chosen.values() if c["form"] == r["form"]) < pk["max_same"]]
            if cands:
                r = min(cands, key=lambda r: (-r["need"], -r["R"], -r["G"], -r["S"], abs(r["idx"] - mid), r["idx"]))
                chosen[r["node"]] = r; added = True
                log.append(f"{r['fid']} 补节奏：第 {lo + 2}–{hi} 节之间没有图")
                break
            log.append(f"第 {lo + 2}–{hi} 节之间没有图，但没有可出图的候选，不补")
        if not added: break
    picked = sorted(chosen.values(), key=lambda r: (r["idx"], r["fid"]))
    if len(picked) > pk["warn_over"]:
        log.append(f"共 {len(picked)} 张，超过 {pk['warn_over']} 张（只提示）")
    for r in rows:
        r["chosen"] = r in picked
    return {"scene": sc["version"], "figure_chain": fc["fingerprint"], "picked": [r["fid"] for r in picked],
            "score": rows, "log": log}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("figure_chain"); ap.add_argument("chain"); ap.add_argument("outline")
    ap.add_argument("--scene", default="wechat-v2"); ap.add_argument("-o")
    a = ap.parse_args()
    fc, chain, outline = (json.load(open(p)) for p in (a.figure_chain, a.chain, a.outline))
    sc = yaml.safe_load(open(HERE / f"scenes/{a.scene}.yaml"))
    res = pick(fc, chain, outline, sc)
    print("| 节点 | 形式 | 类型 | 载荷 | S | G | E | R | T | 分 | 级 | 选 |")
    for r in res["score"]:
        print(f"| {r['fid']} {r['node']} | {r['form']}{'' if r['ready'] else '（暂不能画）'} | {r['need_type']} | {r['load']} | {r['S']} | {r['G']} | {r['E']} | {r['R']} | {r['T']} | {r['need']} | {r['level']} | {'✓' if r['chosen'] else ''} |")
    for l in res["log"]: print("-", l)
    if a.o: json.dump(res, open(a.o, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
