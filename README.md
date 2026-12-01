# 《新冰城传奇》汉化项目

## 游戏信息

- 原名：The Bard's Tale ARPG: Remastered and Resnarkled
- 中文名：新冰城传奇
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
- 同一版本已安装 `Res/Loading.lmp` 的 4 个中文贴图，其中 3 张开场版权画面使用《新冰城传奇》。安装 SHA-256 为 `27e57d6e1f74f74735fac5a4ad824729e51485b57a2fc0ee3e80ceb2957e59fb`，原件位于 `Analysis/original-steam-7828788/Res/Loading.lmp`。
- 改名涉及 4 条常规译文和 5 条图片译文。已回读核对 `Glob` 和 `TM` 语言表及 3 张开场贴图，并校验本机安装文件的 SHA-256。安装报告为 `Analysis/local-title-install.json`。
- 正式名称更正为《新冰城传奇》后，4 条常规译文和 5 条图片译文重新导出。已核对 3 张开场贴图，更新两份语言表和 `Res/Loading.lmp`，本机和候选载荷的 22 个资源校验一致。记录见 `Analysis/local-title-correction-install.json`。
- 字库根据 Noto Serif SC 的字形上边距恢复裁剪后的垂直偏移，修正“一”和中文标点的位置。依据 REA 6.4.0 和 Ghidra 12.1.4 对 PC 排版函数 `0x6610d0` 的检查，引擎在空格字形处按段计算换行，字幕调用的宽度参数为 560。
- `build_vat_patch.py` 逐次构建都按三套字库的最大字宽检查所有常规译文。连续中文按 384 排版单位预留余量，优先在标点处分段，保留格式符和 URL。19 份语言表中共 2,487 条增加了可换行点，包括 Ho 和 TM 的酒馆歌词。正式 CSV 保留原译文。构建会回读全量语言表，遇到仍无法分段的超宽中文时停止，并输出 `layout-report.json`。旧版 Mac 帮助中的长 URL 保留完整，单独列入报告。
- Steam Build 7828788 已同步全量排版修订，安装清单及 22 个文件逐项校验通过。本机报告为 `Analysis/local-wrap-install.json`。字幕边距、换行行数、动态 UI 和歌曲时间轴仍须游戏内核对。
- 载入提示 `Glob` ID 118 曾在字体切换时复用由 `gamefonta_pc.fnt` 转换的字形编号，再用 `gamefonta_inxile_pc.fnt` 绘制，导致「读取中……」变成无关字形。三套字库现在统一新增字形的编号，保留原字形记录和字距表。构建检查全部 2,590 个正式译文用字及符号的跨字体兼容性，游戏专用控制符沿用原引擎处理。已离线复现旧编号错配并验证新编号可以跨三套字库互用，安装报告为 `Analysis/local-shared-fonts-install.json`。
- 后续全量审计区分了引擎专用指令和实际使用字库绘制的图标。攻击、防御、保存等 10 种图标沿用原版位图，在三套字库中统一编号。构建校验 2,604 个译文用字和符号，并逐条回读 19 份语言表中的字形编号。更新一份字库和两份语言表后，本机与候选载荷的全部 22 个文件哈希一致，记录见 `Analysis/local-full-font-audit-install.json`。图标的实际显示仍待复测。

## 已知问题

- 测试时使用 Steam 英语语言槽。从开场版权画面、主菜单、新游戏对白开始，检查中文字形、换行、按键图标和长句。游戏内显示与存档流程待用户实测。
- 图片测试版覆盖启动版权画面、教程提示与部分经典版磁盘管理。其余候选视觉返修、场景贴图、歌曲时间轴及附带经典三部曲正文留待后续。

## 版本记录

- 2026-11-27 初始化汉化项目，启用图片文字汉化。
- 2026-11-27 正式文本 6,339 条通过审校，启动等 10 张图片及常规文本同步到本机 Steam 版。
- 2026-11-27 汉化用名改为《新冰城传说》，新版常规文本和开场贴图同步到本机 Steam 版。
- 2026-11-30 调整中文字幕断行点和中文字形垂直偏移，本机已同步。
- 2026-11-30 将字幕断行扩展为全量字宽检查，覆盖酒馆歌词并同步本机。

## 对外发布

- v1.0 `新冰城传奇_子非鱼汉化1.0.zip` 支持 Windows Steam Build 7828788，使用英语语言槽及原游戏启动入口。
- 2026-11-30 已发布 v1.0。ZIP 完整性、隔离安装与升级、卸载以及公开下载的 SHA-256 均已校验。[v1.0 发布页](https://github.com/zfyu222/the-bards-tale/releases/tag/v1.0)
- v1.0 的更新包统一使用《新冰城传奇》，包含更正后的译文、开场贴图和补丁说明。
- 载荷包括 19 份 VAT 语言表、3 个 LMP 文件，共 22 个资源。安装配置和载荷清单位于 `Dispatch/`。
- 发布封面根据 Steam 官方主图制作，已按正式名称更正。[封面](Dispatch/Artwork/title-corrected.jpg) · [封面来源](Dispatch/Artwork/source.md)
- [项目 Releases](https://github.com/zfyu222/the-bards-tale/releases/) · [问题反馈](https://github.com/zfyu222/the-bards-tale/issues)

### Steam 和 GOG 通用包

- v1.0 通用包位于 `Dispatch/Steam-GOG/`。同一安装脚本按原版 EXE 的 SHA-256 选择 Steam Windows Build 7828788 或 GOG Windows 2.2.b（67699），两个版本均使用英语语言槽。两版共用 18 个汉化资源，GOG 使用独立构建的字库和 `Glob`、`Ho`、`TM` 语言表。
- 2026-12-01 使用 innoextract 1.9 从本地 GOG 离线安装包解出原版文件，核对了 22 个载荷目标。隔离回放覆盖 Steam 旧包升级、GOG 首装、双版重复安装和卸载，以及 GOG 原件哈希不匹配时的拒绝行为。本机 Steam 资源已核验，GOG 测试目录 `Analysis/gog-2.2b-67699` 已应用补丁。GOG 游戏画面待实测。程序报告位于 `Analysis/dual-patch-report.json`。
- 重建时，先用下方 VAT 命令的 `--originals` 指定未汉化的 GOG 2.2.b 根目录，并用 `--out` 指定独立目录保存 GOG 构建。随后运行 `python build_dual_patch.py <Steam补丁ZIP> <GOG原版根目录> <GOG构建目录> installer/player_installer.ps1 <输出ZIP>`。[构建入口](build_dual_patch.py) · [随包安装器源码](installer/player_installer.ps1)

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
