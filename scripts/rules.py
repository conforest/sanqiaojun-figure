#!/usr/bin/env python3
"""推文图排版规则：所有尺寸从"图在手机上实际显示多宽"倒推出来。
python3 rules.py [画布宽=1080] [手机上显示宽 pt=343] → 输出 CSS 变量（尺寸部分）"""
import sys

READ_PT = {"title": 26, "lead": 19, "body": 16, "note": 13.5, "sign": 10}   # 手机上看起来应有的字号（pt）
MIN_PT = 13      # 自检：任何正文在手机上不小于 13pt（签名除外）


def sizes(W=1080, view=343):
    k = view / W                      # 1 张图像素 → 手机上多少 pt
    fs = {n: round(pt / k) for n, pt in READ_PT.items()}
    b = fs["body"]
    sp = {"xs": .3, "s": .5, "m": .8, "l": 1.3, "xl": 2.0, "xxl": 3.0}
    v = {f"--fs-{n}": f"{x}px" for n, x in fs.items()}
    v.update({f"--sp-{n}": f"{round(b * r)}px" for n, r in sp.items()})
    v.update({"--pad-x": f"{round(W * .085)}px", "--pad-y": f"{round(W * .1)}px", "--r": f"{round(b * .5)}px", "--W": f"{W}px",
              "--min-px": f"{round(MIN_PT / k)}px"})
    return v, round(MIN_PT / k), fs["sign"]


if __name__ == "__main__":
    a = sys.argv[1:]
    v, *_ = sizes(int(a[0]) if a else 1080, float(a[1]) if len(a) > 1 else 343)
    print(":root{" + ";".join(f"{k}:{x}" for k, x in v.items()) + "}")
