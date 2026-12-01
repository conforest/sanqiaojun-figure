"""作图效果：每个配图节点用哪种效果出图。默认「信息图」（推文配图原来的样子），可以在这篇的 effects.json 里逐个节点换。

python3 scripts/effects.py list                         列出作图效果目录（catalog/effects.yaml）
python3 scripts/effects.py plan <文章目录>/effects.json   每个配图节点用什么效果、哪个入口出图，并自检

自检：效果在目录里；节点在配图链里；一篇一套配色（顶层 theme，在配色库里、守配色规则）。
海报式两种出法：写了 poster 块的是「海报版」（大字 + 实物主体），只用在情绪 / 记忆节点、最多 2 张、要写为什么；
没写 poster 块的按配图需求的 brief 排（scripts/poster_compose.js：一句话结论、主角、佐证），任何节点都能用，brief 缺了打回配图需求（scripts/brief.py）。顶层 default: 海报式 = 全篇都用海报式。
"""
import json, sys, pathlib, yaml
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE)); import palette, brief as BR

CAT = yaml.safe_load((ROOT / "catalog" / "effects.yaml").read_text(encoding="utf-8"))
REND = yaml.safe_load((ROOT / "catalog" / "renderers.yaml").read_text(encoding="utf-8"))["renderers"]


def plan(path):
    path = pathlib.Path(path); C = json.loads(path.read_text(encoding="utf-8")); base = path.parent
    chain = json.loads((base / C["figure_chain"]).read_text(encoding="utf-8"))["nodes"]
    over, rows, errs, A = C.get("nodes", {}), [], [], CAT.get("article", {})
    # 配色：顶层 palette（家族 + 各场景明暗）或 theme（一套主题，全篇一样）
    spec = C.get("palette") or C.get("theme"); theme = None
    if A.get("one_theme"):
        if not spec: errs.append("effects.json 顶层要写 palette（配色家族 + 各场景明暗）或 theme：一篇一个配色家族，封面、配图、小绿书都从里面取")
        else:
            theme, e = palette.resolve(spec, C["scene"]); errs += e
            if isinstance(spec, dict):
                for sc in ("wechat", "cover", "xiaolvshu"):
                    t, e2 = palette.resolve(spec, sc); errs += [x for x in e2 if x not in errs]
                    if t: errs += [x for x in palette.check(t) if x not in errs]
            elif theme: errs += palette.check(theme)
            why = spec.get("why") if isinstance(spec, dict) else C.get("theme_why")
            if not why: errs.append("配色没写为什么这篇用它（palette.why 或 theme_why）")
        for k, o in over.items():
            if o.get("theme") and o["theme"] != theme: errs.append(f"{k} 另写了配色 {o['theme']}，一篇只用一套（{theme}）")
    posters = [k for k, o in over.items() if o.get("effect") == "海报式" and o.get("poster")]   # 只数海报版
    sf = base / C.get("specs", "figure-specs.json"); specs = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
    if len(posters) > A.get("poster_max", 99): errs.append(f"海报式用了 {len(posters)} 张（{'、'.join(posters)}），一篇最多 {A['poster_max']} 张")
    for k in over:
        if not any(n.get("fid") == k for n in chain): errs.append(f"{k} 不在配图链里")
    for n in chain:
        fid = n.get("fid"); o = over.get(fid, {}); eff = o.get("effect", C.get("default", CAT["default"])); E = CAT["effects"].get(eff)
        if E is None: errs.append(f"{fid} 的作图效果「{eff}」不在目录里"); continue
        if E.get("by_form"):
            r = REND.get(n["form"]["suggest"], {}); comp = r.get("component") if r.get("ready") else None
            rows.append({"fid": fid, "effect": eff, "entry": E["entry"], "how": (comp or "暂不能出图") + (f" · {theme}" if comp and theme else "")})
            continue
        if eff == "海报式" and not o.get("poster"):   # 按 brief 排：不限节点类型；默认全篇海报式时，只管有配图规格（选中出图）的节点
            if fid not in over and fid not in specs: continue
            be = BR.check(fid, n["need"].get("brief"), specs.get(fid)); errs += [e + "（请配图需求补）" for e in be]
            if not be: rows.append({"fid": fid, "effect": "海报式", "entry": E["entry"], "how": f"主角 {n['need']['brief']['hero']['kind']} · {theme or ''}"})
            continue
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
        C = json.loads(pathlib.Path(a[1]).read_text(encoding="utf-8")); spec = C.get("palette") or C.get("theme")
        print("配色：" + (spec if isinstance(spec, str) else f"{spec['family']}（" + "，".join(f"{n} 用 {palette.resolve(spec, k)[0]}" for k, n in (("wechat", "推文"), ("cover", "封面"), ("xiaolvshu", "小绿书"))) + "）") if spec else "配色：没写")
        for r in rows: print(f"{r['fid']}  {r['effect']:<4}  {r['entry']:<26} {r['how']}")
        for e in errs: print("✗ " + e)
        print(f"作图效果自检 {len(errs)} 项不过" if errs else "作图效果自检通过")
        sys.exit(1 if errs else 0)
