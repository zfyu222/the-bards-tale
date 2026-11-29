# 《新冰城传说》汉化项目

## 游戏信息

- 原名：The Bard's Tale ARPG: Remastered and Resnarkled
- 中文名：新冰城传说（汉化用名）
- 开发商：inXile Entertainment
- 发行商：inXile Entertainment、Xbox Game Studios
- 平台与版本：Steam Windows，AppID 41900，本机 Build ID 7828788
- Steam 发售日期：2005-06-17
- 引擎：Snowblind Studios 授权引擎。安装目录包含 Windows 原生可执行文件和 LMP、GOB、TEX 资源。
- 翻译源语言：英语。Steam 商店列出英、法、意、德、西、波、俄语。
- ESRB T（13+），内容提示包括血液、粗俗语言、暗示性主题、饮酒和暴力。

[Steam 官方商店](https://store.steampowered.com/app/41900/) · [官方 PC 手册](https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/41900/manuals/BT_PC_Mnl_Guts.v10_d.pdf)

## 游戏简介

玩家扮演一名厌倦了跑腿和清理地窖老鼠的吟游诗人，以魔法乐曲召唤伙伴，在城镇、地牢和荒野间冒险。游戏以喜剧笔调调侃奇幻动作角色扮演游戏的惯例。Steam 版同时收录早期经典三部曲。[Steam 官方商店](https://store.steampowered.com/app/41900/)

## 汉化目标

- 主游戏界面、剧情对白、字幕及图片中可读文字。
- 目标语言：简体中文。
- 图片文字翻译：启用，见 localization_project.json。
- 附带的经典三部曲单独核对资源与回填路径。

## 技术栈

| 环节 | 工具 |
|------|------|
| 提取 | Python 3，逐文件解析语言表并绑定资源记录 |
| 翻译 | StaticHanHua 共用流程，沿用工作区 API 优先级，常规文本独立润色与审校 |
| 回填 | Python 3、Pillow、fontTools，重建 Snowblind VAT、FNT 与索引贴图 |

## 文本提取

- `Res/Levels/*/vat/English.lang` 含 19 份语言表、7,028 条槽位。UTF-16LE，记录为 uint16 字符串 ID 加 NUL 结尾文本，每份文件以 0xFFFF 结束。逐文件按原记录顺序重编码并与原件逐字节对照。
- 单列 CSV 保存 6,339 条可翻译资源记录，含 5,550 种不同原文。略去 688 条空白槽位及全局缺字哨兵。同文保留独立记录，映射记录原文件哈希、ID、偏移和原文哈希。
- `Res/Sys/menusdx_en.rni` 中的数字引用用于标注全局菜单文本。歌曲的 `Res/Sys/karaoke.rni` 带时间轴和音节控制符，另待处理。
- 从工作区根运行 `python Projects/the-bards-tale/extract_lang.py Projects/the-bards-tale/Game Projects/the-bards-tale/the-bards-tale_text.csv`。

## 图片文字提取

- 首批覆盖 `Res` 中独立 LMP 的索引贴图和启动配置工具 DDS。导出 322 张、按可见像素去重后 300 张，保留容器成员、偏移与哈希。场景 TEX 及嵌套 GOB 暂未计入首批。
- PP-OCRv6 medium CUDA 扫描 300 张、检测 525 个区域。本地 Qwen3-VL 复核 66 张，当前对话逐图裁决 36 张，确认 55 条原文、79 个位置。筛除的贴图仍可能有文字。
- `ImageText/lmp-policy.json` 保存拉丁文字路由和已看到文字的三张校准贴图。映射及独立图片翻译数据已生成。
- 首批 55 条图片译文已完成独立润色、审校和导出。20 张候选中，6 张磁盘管理贴图、3 张启动版权页面和 1 张教程提示通过清字、成图及游戏调色板回读。其余 10 张仍需处理标题、边缘笔画或残字。

## 翻译

- 由 `game-translate` 使用工作区已有 API 优先级及费用配置。常规文本与图片分别维护。6,339 条常规译文完成术语冻结、试译、润色、独立审校与最终语境裁决。
- `the-bards-tale_text_translated.csv` 与原文按资源 ID 一一对应。导出校验见 `TranslateFiles/reports/final_validation.json`。回填前逐条额外核对按键、交互图标与 C1 控制字。

## 回填

- `build_vat_patch.py` 校对正式译文和验收报告哈希，按路径和 ID 重建 19 份英文槽 VAT 表。构建后逐条回读 6,339 条译文、689 个空槽或哨兵，并校验所有按键、交互图标和控制字。
- `Res/font.lmp` 的三个 PC 字库保留原字形、索引和字距表，新增中文字形采用 Noto Serif SC。构建覆盖 2,516 个字符候选，其中高码位的 676 个字符使用游戏资源中已有的低码位映射方式。字形、坐标、原图像素与资源目录均做回读检查。
- Steam Build 7828788 已同步 19 份英文槽语言表及 `Res/font.lmp`。20 个资源逐项验证安装文件和原件备份的 SHA-256。原件备份位于 `Analysis/original-steam-7828788/`，安装报告为 `Analysis/local-vat-install-v2.json`。
- Steam Build 7828788 已安装图片测试载荷 `Res/iidiskman.lmp`。替换该容器的 6 个 TEX 成员，保留原调色板和未改区域的像素索引。安装 SHA-256 为 `b54cf31f197fd9efd67bacdeed372737d6f2e1151a223a927d73e57553dd6312`。原件位于 `Analysis/original-steam-7828788/Res/iidiskman.lmp`，实机显示待用户测试。
- 同一版本已安装 `Res/Loading.lmp` 的 4 个中文贴图，其中 3 张开场版权画面使用《新冰城传说》。安装 SHA-256 为 `b368e55d9d852451f7d8af034d43cdefc7ac09cc93951af51d1b9dadb51cbd75`，原件位于 `Analysis/original-steam-7828788/Res/Loading.lmp`。
- 改名涉及 4 条常规译文和 5 条图片译文。已回读核对 `Glob` 和 `TM` 语言表及 3 张开场贴图，并校验本机安装文件的 SHA-256。安装报告为 `Analysis/local-title-install.json`。

## 已知问题

- 测试时使用 Steam 英语语言槽。从开场版权画面、主菜单、新游戏对白开始，检查中文字形、换行、按键图标和长句。游戏内显示与存档流程待用户实测。
- 图片测试版覆盖启动版权画面、教程提示与部分经典版磁盘管理。其余候选视觉返修、场景贴图、歌曲时间轴及附带经典三部曲正文留待后续。

## 版本记录

- 2026-11-27 初始化汉化项目，启用图片文字汉化。
- 2026-11-27 正式文本 6,339 条通过审校，启动等 10 张图片及常规文本同步到本机 Steam 版。
- 2026-11-27 汉化用名改为《新冰城传说》，新版常规文本和开场贴图同步到本机 Steam 版。

## 对外发布

- 首版规划为 `新冰城传说_子非鱼汉化1.0.zip`，支持 Windows Steam Build 7828788，使用英语语言槽及原游戏启动入口。
- 候选载荷包括 19 份 VAT 语言表、3 个 LMP 文件，共 22 个资源。隔离安装、重复安装、覆盖升级、卸载及载荷损坏回放均通过。候选清单和安装配置位于 `Dispatch/`。
- 发布封面根据 Steam 官方主图制作，成图保存在本地 `Dispatch/Artwork/title.png`，来源见[封面记录](Dispatch/Artwork/source.md)。
- 发布包将在完成游戏内验证后通过下列 Releases 页面提供。
- [项目 Releases](https://github.com/zfyu222/the-bards-tale/releases/) · [问题反馈](https://github.com/zfyu222/the-bards-tale/issues)

### 开发与重建

- [常规译文](the-bards-tale_text_translated.csv)、[资源映射](the-bards-tale_text.mapping.json)、[提取入口](extract_lang.py)和[文本回填入口](build_vat_patch.py)。
- [图片译文](the-bards-tale_images_text_translated.csv)、[图片映射](the-bards-tale_images_text.mapping.json)、[贴图导出入口](export_textures.py)和[贴图回填入口](build_texture_patch.py)。
- 使用 Python 3.11 或更新版本及 Pillow、fontTools、NumPy。将本工程放在 [StaticHanHua](https://github.com/zfyu222/StaticHanHua) 的 `Projects/the-bards-tale`，脚本从工作区 `Tools/localization` 读取资源映射助手。准备自有 Steam Build 7828788 原版文件及 [Noto Serif SC](https://fonts.google.com/noto/specimen/Noto+Serif+SC) 字体文件。运行命令时位于本项目目录，输出目录必须是新目录。

```powershell
python extract_lang.py Game the-bards-tale_text.csv
python build_vat_patch.py --project . --translated the-bards-tale_text_translated.csv --validation TranslateFiles/reports/final_validation.json --font <字体路径> --out build-vat
python export_textures.py Game exported-textures
python build_texture_patch.py --game Game --verified <通过视觉验收的贴图目录> --mapping the-bards-tale_images_text.mapping.json --out build-textures --previews texture-previews
```

首次提取会生成英文文本、映射及语境索引。本地已有这些文件时，请在独立目录重提取并比较哈希。图片回填还需同尺寸中文贴图和 `IMAGE_PATCH_MANIFEST.json`。使用 StaticHanHua 的 `game-image-repack` 流程从本地导出的贴图和正式译文准备这些输入。映射可用于核对原版容器、贴图成员及文字位置。
