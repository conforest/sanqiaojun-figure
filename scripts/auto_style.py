"""自动选作图效果和配色（第一步，auto-v0.1）：只给文章，规则算出这篇用哪个配色家族、各场景明暗、每个配图节点用什么效果，并写明理由。

python3 scripts/auto_style.py plan <文章目录> [--picks picks-v2.json] [-o effects.auto.json]
python3 scripts/auto_style.py run <文章目录> <输出目录>    一条命令：自动选 → 出封面、推文配图（信息图 + 海报式）、小绿书，全部自检
python3 scripts/auto_style.py compare <文章目录>/effects.auto.json <文章目录>/effects.json   自动结果和最终定稿逐项对比
python3 scripts/auto_style.py record <文章目录>/effects.auto.json <文章目录>/effects.json    把不一样的地方记成案例（catalog/auto_cases.jsonl），以后按案例调规则

规则（catalog/effects.yaml 的 auto 段）：
- 配色家族：每个家族把明暗两档的「适合的选题」词合起来，按正文出现次数（每个词封顶）+ 标题加分算分，取最高；同分取库里靠前的
- 明暗：推文、封面用浅，小绿书用深（只有一档的家族就用那一档）
- 效果：推文选中的配图里，第一张是情绪类、最后一张是记忆类的改成海报式，其余用默认信息图；海报式最多 2 张
- 新加的配色家族、作图效果，写进 themes/ 和 catalog/ 就自动进候选，不用改这里
海报式的版面（大字、主体、位置）是第二步；这一步如果文章目录里已有这张的海报版面（effects.json 的 poster 块），就沿用，没有就标「待排版」。
"""
import argparse, json, pathlib, sys, datetime, yaml
HERE = pathlib.Path(__file__).resolve().parent; ROOT = HERE.parent
sys.path.insert(0, str(HERE)); import palette
CAT = yaml.safe_load((ROOT / "catalog" / "effects.yaml").read_text(encoding="utf-8")); AUTO = CAT["auto"]


def pick_family(text, title):
    cap, bonus = AUTO["palette_score"]["per_word_cap"], AUTO["palette_score"]["title_bonus"]
    rows = []
    for fam, tones in palette.families().items():
        fits = []
        for n in tones.values():
            fits += [k for k in palette.load(n)["palette"]["fits"] if k not in fits]
        hit = {k: min(text.count(k), cap) + (bonus if k in title else 0) for k in fits if k in text}
        rows.append((sum(hit.values()), fam, hit))
    rows.sort(key=lambda r: -r[0])
    return rows


def plan(art, picks_file=None):
    art = pathlib.Path(art)
    md = next((art / f for f in ("article.with-images.md", "article.md", "post-text.md") if (art / f).exists()), None)
    text = md.read_text(encoding="utf-8") if md else ""; title = text.split("\n", 1)[0].lstrip("# ")
    chain = json.loads((art / "figure_chain.json").read_text(encoding="utf-8"))["nodes"]
    picked = json.loads((art / (picks_file or "picks-v2.json")).read_text(encoding="utf-8"))["picked"]
    old = json.loads((art / "effects.json").read_text(encoding="utf-8")) if (art / "effects.json").exists() else {}
    # 配色
    rows = pick_family(text, title); sc, fam, hit = rows[0]
    tones = palette.families()[fam]
    tone = {k: (v if v in tones else next(iter(tones))) for k, v in AUTO["tones"].items()}
    runner = f"；第二名 {rows[1][1]}（{rows[1][0]} 分）" if len(rows) > 1 else ""
    pal = {"family": fam, **tone, "why": f"自动：{fam} 得分 {sc}（{'、'.join(f'{k}×{v}' for k, v in sorted(hit.items(), key=lambda x: -x[1]))}）{runner}；推文、封面用浅，小绿书用深"}
    # 效果
    by = {n["fid"]: n for n in chain}; seq = [f for f in picked if f in by]; nodes = {}
    for i, f in enumerate(seq):
        nt = by[f]["need"]["need_type"]
        why = None
        if i == 0 and nt == AUTO["poster"]["opening"]: why = f"自动：推文第一张配图，是{nt}类，用海报式定情绪"
        if i == len(seq) - 1 and nt == AUTO["poster"]["closing"]: why = f"自动：推文最后一张配图，是{nt}类，用海报式留记忆"
        if why:
            o = {"effect": "海报式", "why": why}
            art_ = old.get("nodes", {}).get(f, {}).get("poster")
            if art_: o["poster"] = art_; o["out"] = old["nodes"][f].get("out", f + ".png")
            else: o["poster_pending"] = "待排版（第二步：自动排海报式版面）"
            nodes[f] = o
    return {"_about": f"自动生成（{AUTO['version']}，{datetime.date.today()}）：配色家族、各场景明暗、每个配图节点的效果都由规则算出，理由写在 why。没写的节点用默认效果「信息图」。",
            "scene": "wechat", "figure_chain": "figure_chain.json", "palette": pal, "nodes": nodes,
            "_score": [{"family": f, "score": s} for s, f, _ in rows[:5]], "_picked": seq}


def run(art, out):
    """自动选完直接出图：封面、推文配图、海报式、小绿书。各场景的配色按家族和明暗取。"""
    import subprocess
    art, out = pathlib.Path(art), pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
    r = plan(art); eff = out / "effects.auto.json"; eff.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    th = {sc: palette.resolve(r["palette"], sc)[0] for sc in ("wechat", "cover", "xiaolvshu")}
    node = lambda *a: subprocess.run(["node", *map(str, a)], capture_output=True, text=True, cwd=ROOT)
    errs, log = [], []
    def go(label, res):
        bad = [l for l in res.stdout.splitlines() if l.startswith("✗")]; errs.extend(f"{label}：{l[2:]}" for l in bad)
        log.append(f"{label}：{'自检通过' if res.returncode == 0 and not bad else f'{len(bad)} 项不过'}")
    if (art / "cover-need.json").exists(): go(f"封面（{th['cover']}）", node(HERE / "render_cover.js", art / "cover-need.json", out / "cover", "--theme", th["cover"], "--variant", "poster"))
    if (art / "figure-specs.json").exists():
        specs = json.loads((art / "figure-specs.json").read_text(encoding="utf-8")); poster = set(r["nodes"])
        info = out / "specs-info.json"; info.write_text(json.dumps([{"id": k, **v} for k, v in specs.items() if k not in poster], ensure_ascii=False), encoding="utf-8")
        go(f"推文信息图（{th['wechat']}）", node(HERE / "render.js", info, out / "figures", "--theme", th["wechat"]))
    ready = {k: v for k, v in r["nodes"].items() if "poster" in v}
    if ready:
        e2 = art / ".effects.auto.tmp.json"; e2.write_text(json.dumps({**r, "nodes": ready}, ensure_ascii=False), encoding="utf-8")
        go(f"推文海报式（{th['wechat']}）", node(HERE / "render_poster.js", e2, out / "figures")); e2.unlink()
    for k, v in r["nodes"].items():
        if "poster_pending" in v: errs.append(f"{k} 选了海报式，但还没有版面（{v['poster_pending']}）")
    if (art / "xiaolvshu-need.json").exists(): go(f"小绿书（{th['xiaolvshu']}）", node(HERE / "render_xiaolvshu.js", art / "xiaolvshu-need.json", out / "xiaolvshu", "--theme", th["xiaolvshu"]))
    return r, log, errs


def diff(a, b):
    out = []
    pa, pb = a.get("palette", {}), b.get("palette", {})
    for k in ("family", "wechat", "cover", "xiaolvshu"):
        if pa.get(k) != pb.get(k): out.append({"what": f"palette.{k}", "auto": pa.get(k), "final": pb.get(k)})
    ea = {k: v["effect"] for k, v in a.get("nodes", {}).items()}; eb = {k: v["effect"] for k, v in b.get("nodes", {}).items()}
    for f in sorted(set(ea) | set(eb)):
        if ea.get(f, "信息图") != eb.get(f, "信息图"): out.append({"what": f"{f}.effect", "auto": ea.get(f, "信息图"), "final": eb.get(f, "信息图")})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd"); ap.add_argument("a"); ap.add_argument("b", nargs="?"); ap.add_argument("--picks"); ap.add_argument("-o")
    x = ap.parse_args()
    if x.cmd == "run":
        r, log, errs = run(x.a, x.b); P = r["palette"]
        print(f"配色：{P['family']}（推文 {P['wechat']}、封面 {P['cover']}、小绿书 {P['xiaolvshu']}）")
        for l in log: print("  " + l)
        for e in errs: print("✗ " + e)
        print("全部自检通过" if not errs else f"{len(errs)} 项不过"); sys.exit(1 if errs else 0)
    if x.cmd == "plan":
        r = plan(x.a, x.picks); s = json.dumps(r, ensure_ascii=False, indent=1)
        if x.o: pathlib.Path(x.o).write_text(s, encoding="utf-8")
        P = r["palette"]; print(f"配色：{P['family']}（推文 {P['wechat']}、封面 {P['cover']}、小绿书 {P['xiaolvshu']}）\n  {P['why']}")
        for f in r["_picked"]: print(f"  {f}  {r['nodes'].get(f, {}).get('effect', '信息图')}  {r['nodes'].get(f, {}).get('why', '')}")
    else:
        a, b = (json.loads(pathlib.Path(p).read_text(encoding="utf-8")) for p in (x.a, x.b)); d = diff(a, b)
        for r in d: print(f"  {r['what']}: 自动 {r['auto']} → 定稿 {r['final']}")
        print("自动结果和定稿一致" if not d else f"{len(d)} 处不一样")
        if x.cmd == "record" and d:
            with open(ROOT / "catalog" / "auto_cases.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"date": str(datetime.date.today()), "rules": AUTO["version"], "article": str(pathlib.Path(x.a).parent.name), "diff": d, "final_why": b.get("palette", {}).get("why")}, ensure_ascii=False) + "\n")
            print("已记成案例：catalog/auto_cases.jsonl")
