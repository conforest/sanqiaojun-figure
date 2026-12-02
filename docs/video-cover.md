# 视频号封面（场景模板 video-cover-v0.1）

> 2026-12-02。方法沿用[推文封面](cover.md)：先写需求再出图、一个焦点、字号从显示大小倒推、不做标题党。区别只有一处：**画面不由配图 skill 画，而由视频当前的风格 skill 出一张静帧**，所以封面和视频长得一样，换风格封面跟着换。

## 用在哪
| 位置 | 看到的是 | 读者要做的 |
| --- | --- | --- |
| 视频号主页格子、搜索结果、聊天分享卡片 | 封面，约 3:4 显示（按常见做法判断，未见官方原文） | 一眼看懂讲什么，想点开 |
| 信息流自动播放 | **第一帧**，不是封面 | 停下来，所以第一帧要亮、主体在画面里 |

## 需求（cover-need.json）
字段同推文封面：`reader_before / after_seeing / need_type / must_see / avoid`，元素层 `role / content / focus / source`，表现层 `form`（封面字大小、位置、取哪一刻的静帧、镜头怎么摆）。样例：`short-video/watermark/cover-need.json`。

## 规则
见 `templates/video-cover.json` 的 `rules`。要点：封面字 ≤ 16 字、两行、一个焦点词；字和主体都在中间 3:4 安全区；主体只露不解释，留一个让人想点开的问题。

## 出图
```
node short-video/tools/render3d.js cover <风格页面> <cues.json> <输出目录> <cover-need.json>
```
产出 `cover-9x16.png`（上传）和 `cover-3x4.png`（主页格子预览），并检查封面字框在不在 3:4 安全区。

## 没有平台原图时
先按常见做法自己做示意，拿到真实界面或数据再微调（本人 2026-12-02 定）。
