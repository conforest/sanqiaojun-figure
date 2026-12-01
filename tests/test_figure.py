"""sanqiaojun-figure 自测：python3 -m pytest -q tests"""
import json, re, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "scripts"

# 与课件 course-html-ppt 定稿的视觉基因一致（改色先改课件那边的 visual-core，再同步到这里）
COURSE_ORANGE = {"hot": "#FF6E2E", "gradient": "linear-gradient(110deg,#FFC07A,#FF6E2E,#E22A0C)"}


def run(*a):
    return subprocess.run(a, cwd=ROOT, capture_output=True, text=True)


def test_theme_matches_course():
    T = json.loads((ROOT / "themes/orange.json").read_text(encoding="utf-8"))
    for k, v in COURSE_ORANGE.items():
        assert T["color"]["accent"][k] == v
    teal = json.loads((ROOT / "themes/teal.json").read_text(encoding="utf-8"))
    assert set(teal["color"]["surfaces"]["ink"]) == set(T["color"]["surfaces"]["ink"])


def test_colors_only_in_themes():
    css = (ROOT / "styles/post.css").read_text(encoding="utf-8")
    # 允许阴影里的黑色 rgba；不允许十六进制色值
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", css)


def test_rules_phone_readable():
    out = run(sys.executable, str(S / "rules.py")).stdout
    v = dict(re.findall(r"--([\w-]+):(\d+)px", out))
    assert int(v["fs-body"]) >= int(v["min-px"]) and int(v["fs-note"]) >= int(v["min-px"])


def test_watermark_plan_check_passes():
    r = run(sys.executable, str(S / "plan_images.py"), "check", "examples/watermark/outline.json", "examples/watermark/images.json")
    assert r.returncode == 0, r.stdout


def test_render_gallery_and_watermark():
    with tempfile.TemporaryDirectory() as d:
        for spec in ("examples/gallery/diagram-specs.json", "examples/gallery/sample-specs.json", "examples/watermark/images.json"):
            r = run("node", str(S / "render.js"), spec, d)
            assert r.returncode == 0 and "✗" not in r.stdout, r.stdout + r.stderr
        for f in Path(d).glob("*.png"):
            w, h = Image.open(f).size
            assert w == 2160 and h > 1000          # 宽 1080 @2x，高随内容


def test_insert_images_keeps_text():
    art = ROOT / "examples/watermark/article.with-images.md"
    lines = [l for l in art.read_text(encoding="utf-8").split("\n\n") if l.startswith("![")]
    assert len(lines) == 5


def test_plan_marks_stuck_and_slot():
    doc = json.loads((ROOT / "examples/watermark/images.json").read_text(encoding="utf-8"))
    for i in doc["images"]:
        assert i["stuck"] and i["slot"] == f"figures/{i['id']}.png"
    r = run(sys.executable, str(S / "plan_images.py"), "slots", "examples/watermark/images.json")
    assert r.returncode == 0 and r.stdout.count("<!-- 配图：") == len(doc["images"])


def test_plan_is_stable_and_need_based():
    outs = []
    for _ in range(2):
        with tempfile.TemporaryDirectory() as d:
            r = run(sys.executable, str(S / "plan_images.py"), "plan", "examples/watermark/outline.json", "examples/watermark/techniques.json", "-o", f"{d}/p.json")
            assert r.returncode == 0, r.stderr
            outs.append(json.loads(Path(f"{d}/p.json").read_text(encoding="utf-8"))["images"])
    assert outs[0] == outs[1]
    assert all(i["need"]["need"] >= 3 and i["brief"]["takeaway"] for i in outs[0])


# 回归：场景标准 wechat-v1 冻结时，两篇样例选出的图。改 scenes/wechat.yaml 或选图规则导致这里变化，
# 要升版本号，并把新旧差异给本人看过再改这里。
FROZEN = {
    "wechat-v1": {
        "examples/watermark/outline.json": ["J_hidden.b1", "J_implicit.b1", "J_lost.b2", "J_follow.b1"],
        "examples/merchant-query/outline.json": ["N2.b1", "N5.b1", "N7.b1", "N10.b1", "N11.b1"],
    }
}


def test_regression_frozen_picks():
    sys.path.insert(0, str(S))
    from plan_images import plan, load_scene, chain_hash
    ver = load_scene()["version"]
    assert ver in FROZEN, f"场景标准升到 {ver}，先在 FROZEN 里登记这一版的样例结果"
    for f, want in FROZEN[ver].items():
        o = json.loads((ROOT / f).read_text(encoding="utf-8"))
        assert o["figure_chain"]["chain_hash"] == chain_hash(o, o["order"]), f"{f} 的配图链和认知链对不上"
        got = [f"{i['node']}.{i['beat']}" for i in plan(o)["images"]]
        assert got == want, f"{f}：冻结时 {want}，现在 {got}"


def test_figure_chain_engine_watermark():
    """配图链引擎：同一份读者模型 + 标注，两次结果一致；误解、探针全覆盖；无校验错误。"""
    import sys as _s
    _s.path.insert(0, str(ROOT / "scripts"))
    import figure_chain as fce
    d = ROOT / "examples/watermark"
    chain, outline = json.load(open(d / "chain.json")), json.load(open(d / "outline.json"))
    notes = json.load(open(d / "figure-notes.json"))
    a, b = fce.build(chain, outline, notes), fce.build(chain, outline, notes)
    assert a == b
    assert a["check"]["errors"] == []
    assert len(a["nodes"]) == 13
    ms = {m for f in a["nodes"] for m in f["source"].get("misconceptions", [])}
    assert ms == {m["id"] for m in chain["misconceptions"]}
    assert {f["chain_node"] for f in a["nodes"]} == {n["id"] for n in chain["nodes"]}


def test_wechat_v2_frozen_picks():
    """推文规则 v2：从配图链里挑图的结果钉住。改规则就升版本、对比差异、本人确认。"""
    import sys as _s, yaml
    _s.path.insert(0, str(ROOT / "scripts"))
    import scene_pick
    d = ROOT / "examples/watermark"
    fc, chain, outline = (json.load(open(d / x)) for x in ("figure_chain.json", "chain.json", "outline.json"))
    sc = yaml.safe_load(open(ROOT / "scenes/wechat-v2.yaml"))
    assert scene_pick.pick(fc, chain, outline, sc)["picked"] == ["F03", "F04", "F06", "F08", "F11"]


def test_cover_scene():
    """封面场景：三个方案都出得来、自检通过、尺寸对；样式只用变量。"""
    css = (ROOT / "styles/cover.css").read_text(encoding="utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", css)
    with tempfile.TemporaryDirectory() as d:
        r = run("node", str(S / "render_cover.js"), "examples/watermark/cover-need.json", d)
        assert r.returncode == 0 and "✗" not in r.stdout, r.stdout + r.stderr
        meta = json.loads((Path(d) / "covers.json").read_text(encoding="utf-8"))
        assert set(meta["variants"]) == {"type", "metaphor", "layers", "poster"}
        for v in meta["variants"].values():
            assert Image.open(Path(d) / v["feed"]).size == (1800, 766)
            assert Image.open(Path(d) / v["share"]).size == (766, 766)
            assert Image.open(Path(d) / v["upload"]).size == (2566, 766)          # 3.35:1 横拼


def test_scene_templates_unified():
    """场景模板：每个场景一份 templates/<场景>.json，字段一致；已上线的都有出图入口。"""
    import sys as _s
    _s.path.insert(0, str(ROOT / "scripts"))
    import scene
    names = {T["scene"] for T in scene.all_scenes()}
    assert {"wechat", "cover", "xiaolvshu", "video"} <= names
    for T in scene.all_scenes():
        assert not scene.check(T), scene.check(T)
        if T["status"] == "online":
            assert (ROOT / T["entry"]).exists()
    x = scene.load("xiaolvshu")["canvas"]["card"]
    assert (x["w"], x["h"]) == (1080, 1440)


def test_xiaolvshu_scene():
    """小绿书：水印篇 9 张卡出得来、自检通过（张数、认知节点全覆盖、文案字数和叫法、穿插、字号、焦点）；尺寸 3:4；样式只用变量。"""
    css = (ROOT / "styles/xiaolvshu.css").read_text(encoding="utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", css)
    with tempfile.TemporaryDirectory() as d:
        r = run("node", str(S / "render_xiaolvshu.js"), "examples/watermark/xiaolvshu-need.json", d)
        assert r.returncode == 0 and "✗" not in r.stdout, r.stdout + r.stderr
        meta = json.loads((Path(d) / "xiaolvshu.json").read_text(encoding="utf-8"))
        assert len(meta["images"]) == 9 and meta["title"] and meta["text"]
        for f in meta["images"]:
            assert Image.open(Path(d) / f).size == (2160, 2880)


def test_palette_library():
    """配色库：每套都守配色规则（纸、墨、一个强调色；不纯白纯黑；不渐变）；没指定时按选题推荐；推文主题不能出小绿书。"""
    sys.path.insert(0, str(S)); import palette
    lib = palette.library()
    assert len(lib) >= 6
    for t in lib:
        assert not palette.check(t["name"]), palette.check(t["name"])
        assert t["palette"]["fits"] and t["palette"]["mood"]
    assert palette.pick("", "这条法规要求加标识，关掉有风险")["name"] == "riso"
    assert palette.check("orange")
    fam = palette.families()
    assert fam["推文橙"] == {"light": "orange-paper", "dark": "orange-card"}
    assert all(set(v) == {"light", "dark"} for v in fam.values()), fam   # 每个家族都一明一暗
    spec = {"family": "推文橙", "wechat": "light", "xiaolvshu": "dark"}
    assert palette.resolve(spec, "wechat")[0] == "orange-paper" and palette.resolve(spec, "xiaolvshu")[0] == "orange-card"


def test_effects():
    """作图效果：默认「信息图」不变，只有 effects.json 里写了的节点换效果；海报式出得来、自检通过；推文画布 1080×1350。"""
    sys.path.insert(0, str(S)); import effects
    rows, errs = effects.plan(ROOT / "examples/watermark/effects.json")
    assert not errs, errs
    eff = {r["fid"]: r["effect"] for r in rows}
    assert eff["F11"] == "海报式" and all(v == "信息图" for k, v in eff.items() if k != "F11")
    with tempfile.TemporaryDirectory() as d:
        r = run("node", str(S / "render_poster.js"), "examples/watermark/effects.json", d)
        assert r.returncode == 0 and "✗" not in r.stdout, r.stdout + r.stderr
        assert Image.open(Path(d) / "F11.png").size == (2160, 2700)


def test_effects_one_article():
    """一篇统一：一套配色；海报式只给情绪 / 记忆节点、最多 2 张；配色库主题的信息图叠印刷感样式。"""
    sys.path.insert(0, str(S)); import effects
    src = json.loads((ROOT / "examples/watermark/effects.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        def plan(c):
            f = Path(d) / "effects.json"; f.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
            (Path(d) / "figure_chain.json").write_text((ROOT / "examples/watermark/figure_chain.json").read_text(encoding="utf-8"), encoding="utf-8")
            return effects.plan(f)[1]
        bad = json.loads(json.dumps(src)); bad["nodes"]["F06"] = dict(src["nodes"]["F11"], theme="forest")
        errs = plan(bad)
        assert any("海报式只给" in e for e in errs) and any("一篇只用一套" in e for e in errs)
        none = json.loads(json.dumps(src)); none.pop("palette")
        assert any("顶层要写 palette" in e for e in plan(none))
        dark = json.loads(json.dumps(src)); dark["palette"] = {"family": "没有这个家族", "xiaolvshu": "dark", "why": "x"}
        assert any("不在配色库里" in e for e in plan(dark))
    css = (ROOT / "styles/post-print.css").read_text(encoding="utf-8")
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b", css)


def test_ipmark_trace():
    """IP 水印：几种摆法；出好的小绿书卡片文件里写着作者（溯源）。"""
    T = json.loads((ROOT / "templates/xiaolvshu.json").read_text(encoding="utf-8"))["ip_mark"]
    assert len(T["variants"]) >= 4 and T["meta"]["Author"]
    with tempfile.TemporaryDirectory() as d:
        r = run("node", str(S / "render_xiaolvshu.js"), "examples/watermark/xiaolvshu-need.json", d)
        assert r.returncode == 0, r.stdout
        assert Image.open(Path(d) / "X3.png").text.get("Author") == T["meta"]["Author"]


def test_auto_style():
    """自动选（auto-v0.1）：水印篇算出来的配色家族、明暗、海报式节点，和本人手动定稿一致。"""
    sys.path.insert(0, str(S)); import auto_style
    r = auto_style.plan(ROOT / "examples/watermark")
    final = json.loads((ROOT / "examples/watermark/effects.json").read_text(encoding="utf-8"))
    assert auto_style.diff(r, final) == [], auto_style.diff(r, final)
    assert r["palette"]["why"].startswith("自动")


def test_auto_poster():
    """海报式自动排版（auto-v0.2）：水印篇 F11 自动挑的主体、大字、版面和本人定稿一致，而且真出图自检全过。"""
    sys.path.insert(0, str(S)); import auto_poster
    c, subj, ch, why, sc = auto_poster.core(ROOT / "examples/watermark", "F11")
    assert (subj, ch) == ("phone", "字") and c["kicker"] == "图被截走后", why
    pal = json.loads((ROOT / "examples/watermark/effects.json").read_text(encoding="utf-8"))["palette"]
    p, why, tries = auto_poster.layout(ROOT / "examples/watermark", "F11", pal)
    assert p and p["layout"] == "左字右机", tries
    # 同一篇里用过的大字、主体不再用
    c2, subj2, ch2, *_ = auto_poster.core(ROOT / "examples/watermark", "F11", used_glyphs=["字"], used_subjects=["phone"])
    assert subj2 != "phone" and ch2 != "字"


def test_poster_brief(tmp_path):
    """模块交接（2026-12-01）：配图需求写 brief 时自检（figure_chain build）；作图按需取用，缺了按固定规则补位、不打回；水印篇全篇海报式出图自检全过。"""
    import subprocess; sys.path.insert(0, str(S)); import brief
    # 配图需求那边的自检
    assert any("缺 brief.line" in e for e in brief.check("F99", {"hero": {"kind": "glyph", "ch": "字"}, "proof": ["一行"]}))
    assert any("最多 3 行" in e for e in brief.check("F99", {"line": "一句", "hero": {"kind": "word", "text": "词"}, "proof": ["a", "b", "c", "d"]}))
    assert brief.check_art(ROOT / "examples/watermark") == []
    # 作图这边：没有 brief 也能补出来，而且每次一样
    art = ROOT / "examples/watermark"; ch = {n["fid"]: n for n in json.loads((art / "figure_chain.json").read_text(encoding="utf-8"))["nodes"]}
    sp = json.loads((art / "figure-specs.json").read_text(encoding="utf-8"))
    kinds = {f: brief.fill(f, None, ch[f], sp.get(f))[0]["hero"]["kind"] for f in ("F03", "F04", "F06", "F08", "F11")}
    assert kinds == {"F03": "device", "F04": "stack", "F06": "clash", "F08": "word", "F11": "glyph"}, kinds
    assert brief.fill("F06", None, ch["F06"], sp["F06"]) == brief.fill("F06", None, ch["F06"], sp["F06"])
    # 有 brief 就照用
    assert brief.fill("F06", ch["F06"]["need"]["brief"], ch["F06"], sp["F06"]) == (ch["F06"]["need"]["brief"], [])
    C = json.loads((art / "effects.json").read_text(encoding="utf-8")); C["default"] = "海报式"; C["nodes"] = {}
    f = art / ".test-brief.json"; f.write_text(json.dumps(C, ensure_ascii=False), encoding="utf-8")
    try:
        r = subprocess.run(["node", str(S / "render_poster.js"), str(f), str(tmp_path)], capture_output=True, text=True, cwd=ROOT)
        assert r.returncode == 0 and "海报式自检通过" in r.stdout, r.stdout + r.stderr
        assert len(list(tmp_path.glob("F*.png"))) == 5
    finally:
        f.unlink()


def test_poster_design_floor(tmp_path):
    """设计底线（2026-12-01，本人：「字段全不全影响内容，海报设计不应该有缺陷」）：配图需求一个 brief 都没写，全靠补位，出图也要过同一套设计自检。"""
    import shutil, subprocess
    art = tmp_path / "art"; shutil.copytree(ROOT / "examples/watermark", art, ignore=shutil.ignore_patterns("unified", "out*", "effects-out", "xiaolvshu", "cover", "blind"))
    fc = json.loads((art / "figure_chain.json").read_text(encoding="utf-8"))
    for n in fc["nodes"]: n["need"].pop("brief", None)
    (art / "figure_chain.json").write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    C = json.loads((art / "effects.json").read_text(encoding="utf-8")); C["default"] = "海报式"; C["nodes"] = {}
    (art / "all.json").write_text(json.dumps(C, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run(["node", str(S / "render_poster.js"), str(art / "all.json"), str(tmp_path / "out")], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0 and "海报式自检通过" in r.stdout, r.stdout + r.stderr
    assert r.stdout.count("补位") == 5
