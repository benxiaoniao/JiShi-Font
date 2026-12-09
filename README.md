# 基石字型 · ZiXing Ke（字形刻体）

100% 全自研的中文字形项目：自研部件骨架库 + 自研拆字表 + 自研拼装/渲染引擎，
程序化生成覆盖 **GB2312 全部 6763 个汉字** 的刻体（仿古籍刻本）TTF，可直接嵌入软件使用。

- 作者 / 设计：陈柏林
- 许可：CC0 1.0 Universal（公有领域，见 LICENSE，可自由商用、修改、再分发，无需署名）
- 字体名：ZiXing Ke / 字形刻体
- 版本：1.1（6763/6763 构建通过）

## 数据纯度声明

本项目不依赖任何第三方字形数据（包括 GlyphWiki、开源 IDS 数据库、现成字体的轮廓或骨架）。
全部 449 个基础部件的笔画骨架坐标均为手工原创设计；6564 条拆字/拼装关系
（含中间字节点）均为本项目自行编写。生成过程只用 Python + fontTools + Pillow。

字形风格参考古籍刻本（公有领域）的**目视判断**，不导入任何现成字库的字体程序或轮廓数据。

## 风格

刻本体：横细竖粗、横右端顿笔、竖起笔顿而收笔垂露、撇出尖、捺带脚、点楔形。

渲染不走"等宽带 + 方角"的几何黑体路线，而是 v3 笔形模型：
中轴抽稀 → 判笔型（横/竖/撇/捺/点）→ 沿轴宽度曲线 → 双侧偏移 → 定半径圆角折角 →
端帽切斜 → 二次曲线平滑出轮廓。笔画密度高的字自动减细，避免独体字糊成黑块。

## 目录结构

```
基石字型项目/
├── data/
│   ├── charset.json              # GB2312 6763 字表（纯字符串列表）
│   ├── decomp/batch00–43.txt     # 自研拆字表（6564 条 IDS 结构）
│   ├── issues.tsv                # 缺陷台账（字/类型/严重度/负责方/状态）
│   ├── audit.tsv                 # 全表体检缺陷榜（程序生成）
│   └── gb18030_l2_gap.txt        # GB18030 级别 2 缺口清单
├── tools/
│   ├── components.py             # 部件骨架库（唯一笔画数据源）
│   ├── engine.py                 # IDS 解析、子框布局、fit 拉伸、Assembler
│   ├── render.py                 # 骨架 → TrueType 轮廓（刻体 v3）
│   ├── build_font.py             # 全量/子集 TTF 构建与字体元数据
│   ├── verify.py                 # 校验：cmap / 空字形 / 包围盒越界
│   ├── check_decomp.py           # 拆字表静态检查
│   ├── inspect_char.py           # 单字精修检查器（结构树、子框 vs 落位、填充率）
│   ├── audit_font.py             # 全表体检打分，输出 data/audit.tsv
│   ├── gen_charset_gb18030.py    # GB18030 分级盘点与缺口导出
│   ├── contact_sheet.py          # 网格/对照/参考样张
│   └── specimen.py               # 单行样张
├── docs/
│   ├── 优化路线.md                # 质量推进阶段（P0–P4）
│   └── GB18030覆盖路线图.md        # 覆盖率扩展的阶段与里程碑
├── dist/                         # 构建产物（本仓库不提交，见 .gitignore）
└── AGENTS.md                     # AI 协同指南（数据格式、工作流、红线）
```

## 使用方法

需要 Python 3.11+、fontTools、Pillow。

```powershell
# 全量构建，输出 dist/ZiXingKe-Regular.ttf
python tools/build_font.py

# 校验（cmap 缺失 / 空字形 / 越界，三项必须为 0）
python tools/verify.py

# 静态检查拆字表
python tools/check_decomp.py

# 单字诊断：结构树 + 子框 vs 实际落位 + 填充率 + 预览图
python tools/inspect_char.py 蓝 --ref C:/Windows/Fonts/simsun.ttc

# 对照样张（上本字体，下参考字体）
python tools/contact_sheet.py dist/ZiXingKe-Regular.ttf 瓣辨辩辫 --cols 4 --ref C:/Windows/Fonts/simsun.ttc out.png

# 全表体检，输出缺陷榜
python tools/audit_font.py --top 20
```

在软件中嵌入：直接加载 TTF（系统安装、Qt/WinForms、Web @font-face 均可），
fsType=0 允许任意嵌入与子集化。

字体文件不随仓库分发，请在本地构建，或到 Releases 页面获取。

## 原理

1. **部件库**（`tools/components.py`）：在 1000×1000 设计空间（y 向下）中以折线/二次曲线
   定义每个基础部件，支持曲线笔宽渐变与位置变体（`木@left`）。
2. **拆字表**（`data/decomp/*.txt`）：用 IDS 前缀表达式描述结构，如 `湖=⿰氵胡`、
   `意=⿱音心`；支持 `字=IDS 比例`、`@[x,y,w,h;…]` 显式子框覆写；多字符部件键用 `{}` 包裹。
3. **拼装引擎**（`tools/engine.py`）：递归解析 IDS，按部件墨迹包围盒拉伸到子框；
   封闭框格、扁头件、底座件分级约束形变，窄旁按类型自动分配宽度占比。
4. **渲染**（`tools/render.py`）：见上文「风格」，输出二次贝塞尔轮廓。
5. **构建**（`tools/build_font.py`）：fontTools FontBuilder 输出 TTF，
   含中英文字体名、作者、CC0 许可、fsType=0。

## 当前状态与已知局限

- 6763 字全部构建成功，`verify.py` 三项校验为 0（PASS）。
- 全表体检（`audit_font.py`）仍有 818 字存在密度/过挤/小件类缺陷，占 12%。
- 已知待修：`瓣辨辩辫` 的中间窄件被横向压扁；`壑爨盥` 等极繁字笔画并连；
  `慈` 等字的上部构件粘连。
- 未包含拉丁字母、标点与 GB2312 符号区。
- 覆盖面扩展（GB 18030-2022）分阶段推进，规划见 `docs/GB18030覆盖路线图.md`。

## 参与

结构与字形的修改请先阅读 `AGENTS.md`：它写明了数据格式、标准工作流（改完必须
全量重建 + 校验 + 样张目视）、多 AI 协同规则和已知踩坑。
