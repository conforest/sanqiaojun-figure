#!/usr/bin/env python3
"""主题 → CSS 变量。  python3 tokens_css.py [主题名=orange] [paper|ink] [缩放=1]
上层（原子、组件、场景）只用这里生成的变量，不写色值。"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]


def css(theme="orange", surface="paper", scale=1.0):
    T = json.loads((HERE / "themes" / f"{theme}.json").read_text(encoding="utf-8"))
    c = T["color"]
    v = dict(c["surfaces"][surface])
    v.update({"--hot": c["accent"]["hot"], "--grad": c["accent"]["gradient"], "--hot-soft": c["accent"]["soft"],
              "--hot-ring": c["accent"]["ring"], "--hot-glow": c["accent"]["glow"], "--hot-tint": c["accent"]["tint"], "--on-hot": c["on_accent"],
              "--page": c["page"][surface], "--font-zh": T["font"]["zh"], "--font-brand": T["font"]["brand_serif"], "--font-display": T["font"].get("display", T["font"]["zh"]), "--font-mono": T["font"].get("mono", "monospace")})
    for k, x in T["type"].items():
        v[f"--fs-{k}"] = str(x) if k == "lh" else f"{round(x * scale)}px"
    for k, x in T["space"].items(): v[f"--sp-{k}"] = f"{round(x * scale)}px"
    for k, x in T["radius"].items(): v[f"--r-{k}"] = f"{x}px"
    v["--line-w"] = str(T["line"]["width"])
    return ":root{" + ";".join(f"{k}:{x}" for k, x in v.items()) + "}"


if __name__ == "__main__":
    a = sys.argv[1:]
    print(css(a[0] if a else "orange", a[1] if len(a) > 1 else "paper", float(a[2]) if len(a) > 2 else 1.0))
