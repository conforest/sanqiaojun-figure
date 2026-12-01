#!/usr/bin/env python3
"""推文图排版规则：所有尺寸从"图在手机上实际显示多宽"倒推出来。数字在 templates/wechat.json（场景模板），这里只是兼容入口。
python3 rules.py [画布宽=1080] [手机上显示宽 pt=343] → 输出 CSS 变量（尺寸部分）"""
import sys
from scene import load, sizes as _sizes

T = load("wechat")
READ_PT = T["read_pt"]   # 手机上看起来应有的字号（pt）
MIN_PT = T["min_pt"]     # 自检：任何正文在手机上不小于这个字号（签名除外）


def sizes(W=1080, view=343):
    t = dict(T, canvas={"main": {"w": W, "h": None, "view_pt": view}})
    return _sizes(t)


if __name__ == "__main__":
    a = sys.argv[1:]
    v, *_ = sizes(int(a[0]) if a else 1080, float(a[1]) if len(a) > 1 else 343)
    print(":root{" + ";".join(f"{k}:{x}" for k, x in v.items()) + "}")
