# 场景模板（2026-11-30）

> 为什么这样排，先看 [visual-logic.md](visual-logic.md)。这里只说「一个场景的尺寸和版式放在哪」。

配图 skill 是一套：需求单格式、六个变量、自动检查、颜色和字体（`themes/*.json`）各场景共用。不一样的只有**画布、手机上的显示大小、字号、版式**，这些每个场景写一份模板，放在 `templates/<场景>.json`。加一个新场景（视频号、课件、海报）= 加一份模板 + 一个出图入口，不改需求、不改检查、不改主题。

## 现有场景
```
python3 scripts/scene.py          # 列出全部场景和自检
python3 scripts/scene.py xiaolvshu card   # 输出这个画布的尺寸变量（字号 px 从显示大小倒推）
```
| 场景 | 模板 | 状态 | 画布 | 手机上显示 | 出图入口 |
| --- | --- | --- | --- | --- | --- |
| 推文配图 | `templates/wechat.json` | 上线 | 1080 × 高随内容 | 约 343pt 宽 | `scripts/render.js` |
| 推文封面 | `templates/cover.json` | 上线 | 2.35:1（900×383）+ 1:1（383×383） | 343pt / 56pt | `scripts/render_cover.js` |
| 小绿书 | `templates/xiaolvshu.json` | 上线 | 3:4（1080×1440） | 铺满屏宽约 375pt；首图在信息流约 180pt（待实测） | `scripts/render_xiaolvshu.js` |
| 视频号封面 | `templates/video-cover.json` | 上线 v0.3 | 9:16（1080×1920）一张，字和主体放中央 1:1 核心区 | 信息流 6:7、主页和分享 3:4、微信分享可能 1:1 | `scripts/render_poster.js`（海报式，[video-cover.md](video-cover.md)） |
| 短视频画面 | `templates/video.json` | 上线 v0.1 | 9:16（1080×1920），内容只放安全区，下面留字幕带和平台按钮 | 约 375pt | `scripts/render_video.js` |
| 课件 | `templates/deck.json` | 外部 | 16:9（1920×1080） | — | course-html-ppt |

## 每份模板的字段
| 字段 | 管什么 |
| --- | --- |
| `scene` `version` `label` `status` `entry` | 是哪个场景、第几版、上线没有、用哪个脚本出图。改数字要升 `version` |
| `canvas` | 一个或几个画布：`w`、`h`（`null` = 高随内容）、`view_pt`（在手机上实际显示多宽） |
| `dpr` | 出图倍率（2 = @2x） |
| `surface` | 底色用主题里的哪一面（`ink` 暗底 / `paper` 浅底） |
| `read_pt` `min_pt` | 想让读者看到的字号（pt）和下限。px = pt ÷（view_pt ÷ w），`scripts/scene.py` 算 |
| `pad_ratio` | 留白占画布宽的比例 |
| `layout` | 这个场景怎么排：文字说明 + 能参数化的版式数字 |

推文配图原来的数字写在 `rules.py` 里，现在搬到 `templates/wechat.json`，`rules.py` 只是兼容入口，出图结果一个像素都没变。

注意和 `scenes/*.yaml` 区分：`scenes/` 放的是**筛选标准**（配图链里哪几张给推文用），`templates/` 放的是**版式**（图长什么样）。
