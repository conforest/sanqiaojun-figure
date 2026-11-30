#!/usr/bin/env python3
"""场景模板：一个场景一份 templates/<场景>.json，写画布、手机上的显示大小、字号（pt）、版式。
python3 scene.py            列出全部场景
python3 scene.py <场景> [画布]  输出这个画布的尺寸 CSS 变量（字号 px 从显示大小倒推）
python3 scene.py <场景> <画布> --effect 海报式   字号用作图效果自己的 pt 表（catalog/effects.yaml），画布和显示大小用场景的"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEED = ["scene", "version", "label", "status", "entry", "dpr", "surface", "canvas", "read_pt", "min_pt", "pad_ratio", "layout"]


def load(scene):
    return json.loads((ROOT / "templates" / f"{scene}.json").read_text(encoding="utf-8"))


def all_scenes():
    return [load(p.stem) for p in sorted((ROOT / "templates").glob("*.json"))]


def check(T):
    e = [f"{T.get('scene', '?')} 缺 {k}" for k in NEED if k not in T]
    for name, c in T.get("canvas", {}).items():
        for k in ("w", "h", "view_pt"):
            if k not in c: e.append(f"{T['scene']}.canvas.{name} 缺 {k}")
    if T.get("status") == "online" and not T.get("entry"): e.append(f"{T['scene']} 已上线但没有出图入口")
    return e


def sizes(T, canvas=None):
    """字号 px = 想要的 pt / (显示宽 pt / 画布宽 px)。返回 CSS 变量、最小字号 px、署名字号 px"""
    C = T["canvas"][canvas or next(iter(T["canvas"]))]
    W, k = C["w"], C["view_pt"] / C["w"]
    fs = {n: round(pt / k) for n, pt in T["read_pt"].items() if isinstance(pt, (int, float))}
    b = fs.get("body", 50)
    sp = {"xs": .3, "s": .5, "m": .8, "l": 1.3, "xl": 2.0, "xxl": 3.0}
    v = {f"--fs-{n}": f"{x}px" for n, x in fs.items()}
    v.update({f"--sp-{n}": f"{round(b * r)}px" for n, r in sp.items()})
    v.update({"--pad-x": f"{round(W * T['pad_ratio']['x'])}px", "--pad-y": f"{round(W * T['pad_ratio']['y'])}px", "--r": f"{round(b * .5)}px", "--W": f"{W}px",
              "--min-px": f"{round(T['min_pt'] / k)}px"})
    if C.get("h"): v.update({"--H": f"{C['h']}px", "--u": f"{C['h'] / 100}px"})
    return v, round(T["min_pt"] / k), fs.get("sign")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        for T in all_scenes():
            cs = " / ".join(f"{c['w']}×{c['h'] or '自适应'} 显示约 {c['view_pt']}pt" for c in T["canvas"].values())
            print(f"{T['scene']:<10} {T['status']:<8} {T['version']:<16} {T['label']}：{cs}")
            for e in check(T): print("  ✗", e)
    elif "--effect" in a:
        i = a.index("--effect"); eff = a[i + 1]; del a[i:i + 2]
        import yaml
        E = yaml.safe_load((ROOT / "catalog" / "effects.yaml").read_text(encoding="utf-8"))["effects"][eff]
        T = load(a[0]); T = dict(T, read_pt=E["read_pt"])
        v, *_ = sizes(T, a[1] if len(a) > 1 else E.get("canvas"))
        print(":root{" + ";".join(f"{k}:{x}" for k, x in v.items()) + "}")
    else:
        v, *_ = sizes(load(a[0]), a[1] if len(a) > 1 else None)
        print(":root{" + ";".join(f"{k}:{x}" for k, x in v.items()) + "}")
