---
name: "sanqiaojun-figure"
description: "三桥君配图：把文章需要图的地方，按场景模板画成手机上看得清的图——推文配图（流程图、架构图、思维导图、界面图、对照表）、推文封面、小绿书卡片组；先写配图需求，自检后出图。与课件 course-html-ppt 共用橙色视觉基因，排版按场景各自定。"
license: "Proprietary - All Rights Reserved"
metadata:
  version: "0.10.0"
  author: "sanqiaojun"
  alias: "conforest"
  copyright_holder: "三桥君"
  copyright: "Copyright © 2026 三桥君. All rights reserved."
  status: "online"
  created: "2026-11-29"
  last_updated: "2026-11-30"
---

# 三桥君推文配图

配图讲的是**关系**：流程、分层、结构、界面。不是文字卡片，也不是把幻灯片缩小贴进文章。

## 什么时候用
- 写公众号文章时，要给某几段配图。
- 已有大纲（outline.json）和写作手法分配（techniques.json），或者直接手写一份配图清单（images.json）。

## 配哪几张：按读者需要算（2026-11-30）
规则见 [docs/figure-need.md](docs/figure-need.md)。认知链大纲给每一拍标 `shape`（信息形状），`plan_images.py plan` 按图需度（形状分 + 缺口分 + 眼见分）选图，张数由内容决定，同一份大纲每次结果一样；每张图输出一份配图需求单（brief），任何配图 skill 都按它出图。

## 和写作并行（2026-11-29）
配图在认知链大纲定稿时就定了：哪一拍配图、解决读者哪个卡点、画什么、出到哪个文件。之后写作和出图同时开工，最后集成。
```
认知链大纲 outline.json
  └─ plan_images.py plan   → images.json（每张图带 stuck 卡点、slot 文件路径）→ 填 data、caption → plan_images.py check
       ├─ 写作：plan_images.py slots images.json 打印配图位注释，照抄进稿子那一拍之后
       │        <!-- 配图：说明 | figures/img1.png | 图注 -->
       └─ 出图：node scripts/render.js images.json <稿子目录>/figures/
  └─ 集成：wechat-post 的 scripts/integrate.py post-text.md images.json
           核对配图位 ↔ 计划、图已出好、图注、图文关键词对得上，再出公众号版和预览台（配图位换成真图）
```
两边只通过 images.json 的 slot 对接，谁先做完都行。集成报「这一节没说到的词」时，多半是图和正文叫法不一样：改图的 data 重出，或回写作改字。

## 一条命令链（旧：先成文、再按原话插图）
```
python3 scripts/plan_images.py plan outline.json techniques.json -o images.json   # 选哪几拍配什么图
#  → 填每张图的 data（字段见 image_types.yaml）、anchor（正文里这一拍的原话片段）、caption（出处图注）
python3 scripts/plan_images.py check outline.json images.json                     # P1–P8，不过不出图
node scripts/render.js images.json out/                                            # 出图 + 自检
python3 scripts/insert_images.py article.md images.json out -o article.with-images.md   # 插图，正文一字不改
```
之后交给公众号排版（wechat-post-skill 的 build_post.py），它认 Markdown 图片行。

## 推文封面（2026-11-30）
场景模板 `templates/cover.json`，规则见 [docs/cover.md](docs/cover.md)。一条命令出 2.35:1 主图、1:1 分享图、3.35:1 上传图和三个方案的手机预览：
```
node scripts/render_cover.js cover-need.json out/ --text 正文.md --title "选用的标题"
```
先写封面的配图原始需求（2.35:1 和 1:1 各一个，字段同配图节点），再出图；上传图是 3.35:1 横拼（左 2.35:1、右 1:1）。封面字和符号上的字只取正文原话；1:1 只放符号；一张图一个焦点；颜色只来自主题。

## 小绿书（2026-11-30）
场景模板 `templates/xiaolvshu.json`，规则见 [docs/xiaolvshu.md](docs/xiaolvshu.md)。一组 3:4 卡片，每张都是一张海报：一个巨型字 + 一个去色实物主体穿插 + 一处强调色 + 底部一段原话说明；一张卡一个判断，内容从配图链取，文案从认知链压缩。**版式规范固定，配色每次按选题从配色库挑**（`python3 scripts/palette.py list`，需求单写 `theme.name` 和 `theme.why`），配色只能有纸、墨、一个强调色，不纯白纯黑、不渐变。
```
node scripts/render_xiaolvshu.js xiaolvshu-need.json out/
```

## 短视频画面（2026-12-01）
场景模板 `templates/video.json`（9:16，1080×1920）。一句口播一个画面需求（同一环几句可共用一张），字段和配图节点一样：观众此刻卡在哪（viewer_before）、看完多知道什么（after_seeing）、必须看到什么（must_see），再选画面 recipe（hook 开头 / spot 圈位置 / layers 分层 / quote 原文高亮 / ui 界面 / ask 自问）。画面不写字幕，内容只放安全区（上留状态栏，下留字幕带和平台按钮）。一张一个焦点，画面标题 ≤12 字。
```
node scripts/render_video.js frames-need.json out/ [--guides]   # 出 F1.png…、frames.json、preview.png（--guides 叠安全区示意）
```
样例：`examples/watermark/video/`。合成（慢推、硬切、烧字幕、配音）在短视频那边做，不在这里。

## 全自动（2026-11-30）
只给文章目录，一条命令：`python3 scripts/auto_style.py run <文章目录> <输出目录>`。规则自动选配色家族、各场景明暗、每个配图节点的效果（理由写在 effects.auto.json），然后出封面、推文配图、海报式、小绿书并自检。选了海报式但还没有版面的节点，自动排版（`scripts/auto_poster.py`）：主体从素材库 `catalog/subjects.yaml` 按词挑，大字按规则打分挑，版面从 `catalog/poster_layouts.yaml`（都来自已通过的海报）逐个真出图自检，第一个全过的用；加 `--fresh` 就全部重新自动排。新素材、新版面写进 catalog 就自动进候选。**默认全篇海报式（2026-12-01）**：每张图都走 `render_poster.js`；没写 poster 块的按配图需求的 brief 排（一句话结论 + 主角 + 佐证，底层逻辑见 docs/poster-logic.md），brief 是配图需求写需求时一起填的预设字段；缺了作图这边按固定规则补位（`scripts/brief.py fill`），不打回。见 docs/figure-chain-engine.md 五½。

## 作图效果（2026-11-30）
每个配图节点有默认效果「信息图」（推文配图原来的样子，不变），也可以逐个节点换成别的效果，比如「海报式」（和小绿书同一套：巨型字 + 去色实物 + 一处强调色）。目录 `catalog/effects.yaml`，这篇换哪些写在 `effects.json`：
```
python3 scripts/effects.py plan effects.json                 # 每个节点用什么效果，自检
node scripts/render_poster.js effects.json <稿子目录>/figures/  # 出海报式的那几张，其余照旧 render.js
```
**一篇统一**：一篇一个配色家族（`effects.json` 顶层 `palette`；同一个强调色，各场景可挑明暗，比如推文白卡纸、小绿书黑卡纸）；文中以信息图为主，海报式最多 2 张、只给情绪 / 记忆类节点；配色库主题出的信息图自动去掉发光、渐变、圆角卡片。**IP 不做落款**：所有图的 IP 名都是背景大字（很淡、出血裁掉一部分，几种摆法轮换，第一眼看不出、细看认得出），PNG 文件里写入作者信息用来溯源（`scripts/png_meta.py read`）；配置在各场景模板的 `ip_mark`。见 [docs/figure-chain-engine.md](docs/figure-chain-engine.md) 五½。

## 场景模板（2026-11-30）
每个场景一份 `templates/<场景>.json`：画布、手机上的显示大小、字号、版式。现有推文配图、推文封面、小绿书，短视频和课件只登记。`python3 scripts/scene.py` 列出全部。加新场景 = 加一份模板和一个出图入口，需求、检查、主题都不动。见 [docs/scenes.md](docs/scenes.md)。

## 五种图（image_types.yaml）
| type | 图 | 默认由什么触发 | 手机上的取舍 |
|---|---|---|---|
| flow | 流程图 | 拆成步骤（H05）、替产品做决定（H18） | 主干竖排，出口挂右侧；没有出口时主干占满一行 |
| compare | 对照表 | 前后对照（H07） | 清单式，焦点行描橙线 |
| ui | 界面图 | 手边就能试（H04）、平台原话当证据（H11） | 390×844 完整真实比例，还原常见 App 页面（内容详情页 / 列表页）；昵称头像打码；屏内编号 ↔ 下方说明 |
| arch | 架构图 | 大纲 beat 写 `figure: arch` | 分层竖排，层内模块两列 |
| mind | 思维导图 | 大纲 beat 写 `figure: mind` | 竖向树，不用横向放射 |

## 排版规则（templates/wechat.json）
所有尺寸从"图在手机上实际显示多宽"倒推：1080 宽的图在手机上约 343pt 宽。
- 标题 26pt、结论 19pt、正文 16pt、注释 13.5pt（图内约 82 / 60 / 50 / 43px）；任何正文不小于 13pt（界面图屏内按真实界面字号，豁免）。
- 宽固定 1080，高随内容。不做 PPT 式固定画布。
- 一图一个观点、一个焦点。不加页眉、角标、页脚，只留一条署名。

## 审美规则（本人定稿，2026-11-29）
- **橙色**按课件封面的用法：焦点 = 暗底 + 橙色描边 + 柔光；渐变只上字；不铺大块渐变（会有 AI 味）。
- **图里只放内容**：不写"方案原型""示意""按真实比例画"之类制作备注；出处放在图下方的图注里。
- **界面图要像真的**：真实比例、灵动岛在正中（距顶 11、126×37）、状态栏两耳对称；不画任何品牌 logo、名称和专属配色；用户昵称、头像默认打码，避免引流。
- 颜色只写在 `themes/*.json`；`styles/post.css` 只用变量（测试会查）。

## 检查
- `plan_images.py check`：P1 每张图对应大纲一拍 · P2 每节最多一张 · P3 3–6 张 · P4 事实来自这一拍的出处 · P5 相邻不同类 · P6 字数和系统叫法 · P7 截图不自造 · P8 界面图无品牌、已打码、编号和说明对得上、无制作备注。
- `render.js` 出图自检：手机上字号不小于 13pt、焦点只有一个；不过则退出码非 0。
- `render_xiaolvshu.js` 自检：张数、认知节点全覆盖、文案字数和叫法、字号、焦点、首图两向穿插。
- `python3 -m pytest -q tests`：主题与课件一致、色值只在主题、场景模板字段一致、全部样例能出图并通过自检。

## 与其他 skill 的关系
- **course-html-ppt**：共用视觉基因（themes/orange.json 与课件 visual-core 一致，测试里钉住主色）。排版不共用：横屏课件和竖长推文图的最优解相反。
- **sanqiaojun-writer / wechat-post-skill**：写作在要配图的地方留原话，本 skill 按原话插图；排版脚本负责成稿。
- **人设**：`plan_images.py` 读人设里的系统层叫法清单，防止图里出现；路径用环境变量 `SANQIAOJUN_PERSONA` 指定。

## 依赖
Node 18+ 与 playwright（Chromium），Python 3 与 PyYAML、Pillow（测试用）。
