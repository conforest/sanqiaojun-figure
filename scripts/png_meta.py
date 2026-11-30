"""溯源：给 PNG 写入 / 读出作者信息（文本块，画面上看不见）。

python3 scripts/png_meta.py write 图.png '{"Author": "三桥君", ...}'
python3 scripts/png_meta.py read 图.png
"""
import json, sys
from PIL import Image, PngImagePlugin

def write(f, meta):
    im = Image.open(f); im.load(); info = PngImagePlugin.PngInfo()
    for k, v in meta.items(): info.add_itxt(k, str(v))
    im.save(f, pnginfo=info)

def read(f):
    im = Image.open(f); im.load()
    return {k: v for k, v in (im.text or {}).items()}

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "write": write(a[1], json.loads(a[2]))
    else: print(json.dumps(read(a[1]), ensure_ascii=False, indent=1))
