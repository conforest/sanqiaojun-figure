"""作图适配：配图节点（元素清单）→ 本 skill 的出图参数。换作图 skill 就换一个适配器，配图节点不动。

    node_to_spec.py figure_chain.json F08 [--id img4]   # 打印 render.js 能吃的 spec

目前覆盖：对照、实验结果 → compare。其他类型先手填 data（v0.1）。
"""
import argparse, json, re

NEG = re.compile("丢|没|看不出|不跟|只留|不能|不行")


def title(n):
    q = n["need"]["reader_before"]
    q = q if isinstance(q, str) else q[0]
    q = q.rsplit("，", 1)[-1]                   # 只取问题本身那一句，前面的条件（常带品牌名）留给正文
    return q.replace("看出", "看出\n", 1) if len(q) > 10 and "看出" in q else q


def compare(f):
    els = f["elements"]
    rows, focus, answer = [], None, None
    for i, e in enumerate(els):
        if e["role"] == "subject":
            v = next((x for x in els if x.get("of") == i), None)
            if v is None:
                continue
            if v.get("emphasis") == "焦点" or e.get("emphasis") == "焦点":
                focus = len(rows)
            rows.append({"k": e["content"], "v": v["content"]} | ({} if NEG.search(v["content"]) else {"ok": True}))
        elif e["role"] == "text" and e.get("emphasis") == "焦点":
            t = e["content"]
            a, _, b = t.partition("，")
            answer = f"{a}，\n[{b}]" if b else f"[{t}]"
    d = {"title": title(f), "rows": rows, "cites": f["need"]["facts"]}
    if focus is not None: d["focus"] = focus
    if answer: d["answer"] = answer
    return {"type": "compare", "data": d}


ADAPT = {"对照": compare, "实验结果": compare}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("figure_chain"); ap.add_argument("fid"); ap.add_argument("--id")
    a = ap.parse_args()
    f = next(x for x in json.load(open(a.figure_chain))["nodes"] if x["fid"] == a.fid)
    spec = ADAPT[f["form"]["suggest"]](f)
    print(json.dumps([{"id": a.id or a.fid, **spec}], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
