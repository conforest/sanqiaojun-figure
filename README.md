# sanqiaojun-figure

三桥君推文配图 skill：流程图、架构图、思维导图、界面图、对照表，按手机阅读排版，自检后插进正文。用法和规则见 [SKILL.md](SKILL.md)。

```
scripts/      render.js 出图 · render_cover.js 推文封面 · rules.py 排版尺寸 · tokens_css.py 主题变量 · plan_images.py 配图规划与检查 · insert_images.py 插图
styles/       post.css、cover.css（只用变量）
templates/    cover.json 封面场景模板（画布、字号、方案）
themes/       orange.json（默认，与课件一致）· teal.json
image_types.yaml  五种图型、触发手法、字段和字数上限
examples/     gallery/ 每种图一张样例 · watermark/ 水印那篇从大纲到插图的完整样例
tests/        python3 -m pytest -q tests
```
