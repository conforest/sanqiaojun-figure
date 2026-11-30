"""作图效果：每个配图节点用哪种效果出图。默认「信息图」（推文配图原来的样子），可以在这篇的 effects.json 里逐个节点换。

python3 scripts/effects.py list                         列出作图效果目录（catalog/effects.yaml）
python3 scripts/effects.py plan <文章目录>/effects.json   每个配图节点用什么效果、哪个入口出图，并自检

自检：效果在目录里；节点在配图链里；一篇一套配色（顶层 theme，在配色库里、守配色规则）；海报式要写 poster 块和为什么换，只用在情绪 / 记忆节点，最多 2 张。
"""
import json, sys, pathlib, yaml
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE)); import palette

CAT = yaml.safe_load((ROOT / "catalog" / "effects.yaml").read_text(encoding="utf-8"))
REND = yaml.safe_load((ROOT / "catalog" / "renderers.yaml").read_text(encoding="utf-8"))["renderers"]


def plan(path):
    path = pathlib.Path(path); C = json.loads(path.read_text(encoding="utf-8")); base = path.parent
    chain = json.loads((base / C["figure_chain"]).read_text(encoding="utf-8"))["nodes"]
    over, rows, errs, A = C.get("nodes", {}), [], [], CAT.get("article", {})
    theme = C.get("theme")
    if A.get("one_theme"):
        if not theme: errs.append("effects.json 顶层要写 theme：一篇一套配色，封面、配图、小绿书都用它")
        else:
            errs += palette.check(theme)
            if not C.get("theme_why"): errs.append("顶层 theme 没写为什么这篇用它（theme_why）")
        for k, o in over.items():
            if o.get("theme") and o["theme"] != theme: errs.append(f"{k} 另写了配色 {o['theme']}，一篇只用一套（{theme}）")
    posters = [k for k, o in over.items() if o.get("effect") == "海报式"]
    if len(posters) > A.get("poster_max", 99): errs.append(f"海报式用了 {len(posters)} 张（{'、'.join(posters)}），一篇最多 {A['poster_max']} 张")
    for k in over:
        if not any(n.get("fid") == k for n in chain): errs.append(f"{k} 不在配图链里")
    for n in chain:
        fid = n.get("fid"); o = over.get(fid, {}); eff = o.get("effect", CAT["default"]); E = CAT["effects"].get(eff)
        if E is None: errs.append(f"{fid} 的作图效果「{eff}」不在目录里"); continue
        if E.get("by_form"):
            r = REND.get(n["form"]["suggest"], {}); comp = r.get("component") if r.get("ready") else None
            rows.append({"fid": fid, "effect": eff, "entry": E["entry"], "how": (comp or "暂不能出图") + (f" · {theme}" if comp and theme else "")})
            continue
        for need in E.get("needs", []):
            if need not in o: errs.append(f"{fid} 用「{eff}」要写 {need} 块")
        nt = n["need"]["need_type"]
        if eff == "海报式" and A.get("poster_need_types") and nt not in A["poster_need_types"]:
            errs.append(f"{fid} 是{nt}类节点，海报式只给{'、'.join(A['poster_need_types'])}类；讲道理、给证据的图用信息图")
        if not o.get("why"): errs.append(f"{fid} 换了作图效果，没写为什么（why）")
        rows.append({"fid": fid, "effect": eff, "entry": E["entry"], "how": theme or ""})
    return rows, errs


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "list":
        print(f"默认：{CAT['default']}")
        for k, E in CAT["effects"].items(): print(f"{k:<6} {E['entry']:<26} {E['desc']}")
    elif a[0] == "plan":
        rows, errs = plan(a[1])
        print("配色：" + str(json.loads(pathlib.Path(a[1]).read_text(encoding="utf-8")).get("theme")))
        for r in rows: print(f"{r['fid']}  {r['effect']:<4}  {r['entry']:<26} {r['how']}")
        for e in errs: print("✗ " + e)
        print(f"作图效果自检 {len(errs)} 项不过" if errs else "作图效果自检通过")
        sys.exit(1 if errs else 0)
