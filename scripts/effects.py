"""作图效果：每个配图节点用哪种效果出图。默认「信息图」（推文配图原来的样子），可以在这篇的 effects.json 里逐个节点换。

python3 scripts/effects.py list                         列出作图效果目录（catalog/effects.yaml）
python3 scripts/effects.py plan <文章目录>/effects.json   每个配图节点用什么效果、哪个入口出图，并自检

自检：效果在目录里；海报式要写 poster 块、theme 在配色库里且守配色规则、写了为什么选；节点在配图链里。
"""
import json, sys, pathlib, yaml
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE)); import palette

CAT = yaml.safe_load((ROOT / "catalog" / "effects.yaml").read_text(encoding="utf-8"))
REND = yaml.safe_load((ROOT / "catalog" / "renderers.yaml").read_text(encoding="utf-8"))["renderers"]


def plan(path):
    path = pathlib.Path(path); C = json.loads(path.read_text(encoding="utf-8")); base = path.parent
    chain = json.loads((base / C["figure_chain"]).read_text(encoding="utf-8"))["nodes"]
    over, rows, errs = C.get("nodes", {}), [], []
    for k in over:
        if not any(n.get("fid") == k for n in chain): errs.append(f"{k} 不在配图链里")
    for n in chain:
        fid = n.get("fid"); o = over.get(fid, {}); eff = o.get("effect", CAT["default"]); E = CAT["effects"].get(eff)
        if E is None: errs.append(f"{fid} 的作图效果「{eff}」不在目录里"); continue
        if E.get("by_form"):
            r = REND.get(n["form"]["suggest"], {}); comp = r.get("component") if r.get("ready") else None
            rows.append({"fid": fid, "effect": eff, "entry": E["entry"], "how": comp or "暂不能出图"})
            continue
        for need in E.get("needs", []):
            if need not in o: errs.append(f"{fid} 用「{eff}」要写 {need} 块")
        if E.get("palette"):
            th = o.get("theme")
            if not th: errs.append(f"{fid} 用「{eff}」要写 theme（从配色库挑）")
            else: errs += [f"{fid}：{x}" for x in palette.check(th)]
        if not o.get("why"): errs.append(f"{fid} 换了作图效果，没写为什么（why）")
        rows.append({"fid": fid, "effect": eff, "entry": E["entry"], "how": o.get("theme", "")})
    return rows, errs


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "list":
        print(f"默认：{CAT['default']}")
        for k, E in CAT["effects"].items(): print(f"{k:<6} {E['entry']:<26} {E['desc']}")
    elif a[0] == "plan":
        rows, errs = plan(a[1])
        for r in rows: print(f"{r['fid']}  {r['effect']:<4}  {r['entry']:<26} {r['how']}")
        for e in errs: print("✗ " + e)
        print(f"作图效果自检 {len(errs)} 项不过" if errs else "作图效果自检通过")
        sys.exit(1 if errs else 0)
