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
