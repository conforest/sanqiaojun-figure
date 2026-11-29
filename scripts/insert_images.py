#!/usr/bin/env python3
"""把出好的配图插进正文：每张图按 anchor（这一拍在正文里的原话片段）放在那一段后面，图注写出处。
正文一个字不改，只加图片行和图注行。
用法: python3 insert_images.py article.md images.json 图片目录 -o article.with-images.md
"""
import json, sys, os
from pathlib import Path

a = sys.argv[1:]
art, doc, img_dir, out = Path(a[0]), json.loads(Path(a[1]).read_text(encoding="utf-8")), a[2], Path(a[a.index("-o") + 1])
paras = art.read_text(encoding="utf-8").split("\n\n")
rel = os.path.relpath(img_dir, out.parent)
miss = []
for im in sorted(doc["images"], key=lambda i: -int(i["id"][3:])):     # 倒着插，下标不乱
    k = next((j for j, p in enumerate(paras) if im.get("anchor") and im["anchor"] in p), None)
    if k is None: miss.append(im["id"]); continue
    title = im["data"]["title"].replace("\n", "")
    add = [f"![{title}]({rel}/{im['id']}.png)"] + ([f"（{im['caption']}）"] if im.get("caption") else [])
    paras[k + 1:k + 1] = add
    im["status"], im["markdown"] = "已插入正文", add[0]
out.write_text("\n\n".join(paras), encoding="utf-8")
Path(a[1]).write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"插入 {len(doc['images']) - len(miss)} 张" + (f"；没找到位置：{'、'.join(miss)}" if miss else ""))
sys.exit(1 if miss else 0)
