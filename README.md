# 查询角色面板工具 · Genshin Character Panel Tool

绑定 UID 后自动读取「角色展柜」中全部角色的武器 / 等级 / 突破 / 命座 / 五件圣遗物，自动计算站街面板并与游戏服务器实测值（fightPropMap）逐项核对，按 miao-plugin 同口径评分、判定毕业档位、给出发展方向。

纯前端单文件 + Python 标准库本地服务：无第三方依赖、无需账号凭据、不上传任何数据。Windows 另提供免 Python 的单文件 exe（`查询角色面板工具.exe`），双击直接弹出独立的桌面应用窗口（无控制台黑框、无浏览器标签页与地址栏），关闭窗口后后台服务自动退出。

## 功能特性

- **单纯分析改为「输入 UID 不绑定」+ 武器严格几何居中（2026-12-31 第十八次，exe v1.2.8.0）**：① 顶部「绑定分析 / 单纯分析」：单纯分析仍显示 UID 输入框，点「分析 UID」只查这一次，不写入绑定、不记住 UID、不自动读取、不更新已存 UID 档位，手动录入区照常可用；② 武器图标回退到按 alpha 外接框严格几何居中（不再做视觉重心偏移），本体占比提到 98%，左右上下留白对称，不裁边不模糊。
- **界面去插件名 + 横幅满幅 + 武器视觉居中（2026-12-31 第十七次，exe v1.2.7.0）**：① 删除界面与导出长图中全部 `miao-plugin` / `Miao-Plugin` 字样及哈希版本号，页脚只留工具名，规则文案改大白话；② 角色横幅改为完整立绘满宽铺排，配同图强模糊色彩底图（127 角色各一张，2:1，127KB），消除两侧大片空白，角色本体不裁切、不重叠、不模糊；③ 武器按 alpha 投影中位线做视觉重心居中并重建 259 把武器与氛围光，斜置弓/枪/剑在展台中肉眼居中。
- **开放 95 / 100 级 + 新增「单纯分析」模式（2026-12-31 第十六次，exe v1.2.6.0）**：① 角色等级上限从 90 提到 100（对应 6.0 版「无主的命星」突破 95 / 100 级），手动输入、JSON 导入与 UID 展柜解析均支持，角色白值按 miao 成长表 [1,20,40,50,60,70,80,90,100] 插值，面板信息直接显示 Lv.95 / Lv.100；武器等级上限仍为 90；② 顶部新增「UID 展柜分析 / 单纯分析（手动录入）」切换：单纯分析不绑 UID、不请求展柜，直接填角色、武器、圣遗物，按 miao 口径实时出面板、评分与提升方向；模式记在本机浏览器，切回 UID 模式自动恢复展柜分析。
- **武器展台质感与光效（2026-12-31 第十五次，exe v1.2.5.0）**：① 武器槽改为深色磨砂展台（深炭蓝灰渐变），按每把武器立绘自身主色生成 182px 专属径向氛围光（饱和度加权取色 + 适度提亮，PNG 带平滑 alpha，259 把全部覆盖），叠加左上玻璃斜切高光；按星级区分 1px 金属细边（5 星暖金 / 4 星淡紫 / 3 星冷蓝），星级星标同步着色，悬停时光晕轻微提亮；② 武器本体仍是完整立绘 `gacha.webp` 经预乘 alpha LANCZOS 缩放的 448px 锐利图，不裁切、不羽化、不模糊，弓弦与边角完整；③ 修复 html2canvas 导出长图时 `inset` 金属内阴影被误画为暖色矩形的问题（改用真实 `border`），氛围光改用 PNG 规避导出库对 RGBA WebP alpha 的兼容缺陷，网页与导出长图表现一致；④ 骨架屏武器槽同步改为深色展台 + 星级细边。
- **武器 / 圣遗物图标修正（2026-12-31 第十四次，exe v1.2.4.0）**：① 武器图标源换成每把武器目录下的官方完整立绘 `gacha.webp`（256 把武器，含完整弓弦；原 256px `icon.webp` 本身有裁切，且旧管线 alpha<24 清底 + 74% 羽化 + 高斯模糊 alpha 导致缺角与边缘发糊）；按 alpha>2 外接框裁切（半透明边缘与浅色弓弦一律保留）→ 预乘 alpha LANCZOS 缩放（1:1 保真，不做羽化 / 模糊 / 过度锐化）→ 居中放入 448px 方形画布（最长边占 96%），输出 webp q90；仅 3 把没有 gacha 的武器（图莱杜拉的回忆 / 东花坊时雨 / 炎烈狮牙）回退 `icon.webp` 同样居中裁切；② 圣遗物源图 256×256 四周留白 0–56px 不等，统一改为按 alpha 外接框裁切 → 居中放入 192px 方形画布（最长边占 92%），65 套 × 5 件全部视觉居中、大小统一，面板 5 行图标严格对齐；③ 武器 / 圣遗物资产合计从约 11MB 降到 10.6MB，页面与导出长图均使用新资产。
- **角色面板全新重排 + 文字打字入场（2026-12-31 第十三次，exe v1.2.3.0）**：① 文字入场：页头、分节标题、角色名与面板正文按块拆字 / 拆词逐字浮现（仅动 `opacity` / `transform`，合成线程执行不卡顿；标题带闪烁光标，块间错峰 9–16ms），滚动进入视口才触发（IntersectionObserver），导出长图前自动还原为纯文本，`prefers-reduced-motion` 下直接显示；② 角色面板全部打乱重排：首屏为整幅 2:1 官方立绘横幅（`splash`，340px 高、等比完整显示，不裁切 / 不重叠 / 不截头），下方左侧 44px 角色名 + 等级 / 命座 / 好感 / 深渊 / 世界等级，右侧玩家头像昵称、流派切换与「简介」；天赋（50px 圆章）与命座（32px 圆章、未点亮灰化）独立一行；评分带浅灰圆角底（左 112px 环形总评蓝→靛渐变描边动画，右有效副词条 3×3 按列排布：有效蓝点 / 半有效空心圈 / 无效灰点）；属性 4 列小卡带线性图标、权重与 20px 等宽数值；武器卡左 182px 纯白圆角框内 166px 武器图 `contain` 完整显示（去掉旧版光晕、羽化与投影，不再边缘模糊），右侧名称 + 实心星 + 等级精炼 + 攻击 / 副属性 + 被动简介（蓝色等宽数值）；圣遗物改为清单行（72px 徽章 + 名称 / 部位 / 主词条 + 双列副词条带蓝点灰点 + 右对齐分数与评级），去掉每行底色与彩色左边框；伤害表浅色（暴击黑 / 期望蓝），页脚仅保留工具署名与 miao 版本；③ 骨架屏与真实面板同构：摘要条 → 工具条 → 包内顶栏 → 340px 横幅 → 名字 / 简介 → 天赋命座圆章 → 评分带（环形 + 5 行词条）→ 4 列 8 格属性 → 武器卡 → 5 行圣遗物 → 4 段分区标题 → 伤害表 → 署名，加载前后高度差 < 3%，无布局跳动（CLS 0）；④ 文案砍半：删掉多余解释段落、副标题提示与鸡汤句，h2 只留标题，规则区压缩为 6 条短句，页脚精简；⑤ 标签只留异常状态：面板偏差标签仅在核对不一致时出现，其余全部去掉胶囊；⑥ 整行可点：角色 / 武器 / 套装的每一行选择项改为整行 `<label>` 点击；⑦ 全部交互不弹窗套弹窗，结果就地渲染。
- **UID 全自动分析**：绑定一次（存本机 localStorage），每次打开自动读取展柜全部角色并完成分析；支持「更新面板 / 解绑」。
- **更新面板（原「重新读取」）**：读取区按钮改名「更新面板」（线性刷新图标），重新读取 UID 展柜并刷新分析、写入历史快照；页面滚离顶部后右下角会出现悬浮「更新面板」蓝色胶囊按钮（hover 图标旋转、点击水波），任何位置都能一键刷新；打开页面固定回到顶部（不再停在上次滚动位置）。
- **面板零误差**：副词条按强化 roll ID 精确还原（与 miao-plugin 同一张精确值表），主词条取 Enka 服务器精确值，等级 / 突破用 Enka 显式 promote，补齐角色静态被动与全部 2 件套效果；每个角色的面板与 fightPropMap 逐项核对并在卡片上给出核对结果（一致 / 偏差提示）。
- **miao 同口径评分**：逐行移植 miao-plugin 的 `ArtisMark.js` / `ArtisMarkCfg.js`（含同分排序 tie-break），单件 0–70、五件满分 350；随角色白值、武器精炼、套装条件（绝缘 4、西风系列、绿剑 / 护摩 / 薙刀 / 猎人之径等）与 78 份角色自定义规则动态变化。
- **毕业判定**：统一按 miao 总评 —— 175 及格 / 210 小毕业 / 245 大毕业 / 280 极限；双暴分与有效词条仅作参考指标，分析区点名拖累部位与距下一档差距。
- **自有排版风格 V8「Aqua · 苹果简洁风」（2026-12-31 全新改版）**：全站换为浅色 Apple 风——#f5f5f7 浅灰底 + 纯白卡片，单一强调色 Apple Blue #0071e3（语义绿 / 红 / 琥珀仅用于涨跌与告警），去掉多余描边与光晕，用 28px 圆角、留白与 8pt 阶间距区分层级；全页 12 列栅格（外层 1180px、内边距 32px、表单 / KPI / 卡片墙统一对齐）。首屏为宣传片式大字标题（clamp 42–76px、渐变文字、字距 -0.045em）+ 三项真实数据（可查角色 / 圣遗物套装 / miao 数据版本）+ 弹入胶囊标签，页头文案逐行渐显，卡片随滚动进入视口再浮现（IntersectionObserver + 位移淡入，遵循 prefers-reduced-motion）；按钮按压回弹、点击水波、hover 位移与图标微动效；右下角悬浮「更新面板」为蓝色胶囊、hover 图标旋转 90°。全站 emoji / 字符图标（★ ↻ ⇄ ▲ ▼ ← ✓ ⚠）全部替换为极简单色线性 SVG（星级为实心星，属性图标为 CSS mask 线性图标）；字体改为干净的无衬线英文栈（SF Pro Display / Inter / Segoe UI Variable / PingFang SC）+ 等宽数字栈（SF Mono / Cascadia Mono，tabular-nums）。角色面板改为浅色档案卡：浅灰渐变 hero + 右侧立绘 + 白色渐隐遮罩、46px 角色名，评分卡白底悬浮（-58px 负外边距，环形总分蓝→靛渐变、入场描边动画，有效副词条标题显示「N 条 · 五件合计」），天赋 / 命座徽章化，属性 2 列小卡（线性图标 + 等宽大数字 + 权重芯片 + 基础/加成），武器卡浅灰底 + 实心星 + 白色属性胶囊，圣遗物行去掉底板直接展示高清徽章 + +20 胶囊角标 + 三档词条（有效实心蓝点 / 半有效空心点 + 淡蓝底条 / 无效灰点弱化），伤害表为浅色表格（暴击黑 / 期望蓝、单值行跨列），各分区副标题改为真实业务数据（装备星级等级精炼 / 件数与 miao 总分 / 目标等级与敌人 / 站街面板）。历史快照：结论横幅改用线性箭头圆标、六项变化卡带涨跌箭头图标、走势图重绘为平滑曲线（Catmull-Rom→贝塞尔）+ 淡蓝渐变面积 + 虚线网格 + 白心蓝边数据点 + 最新蓝点，等宽字体坐标轴；导出长图底色改为 #ffffff。页面文案整体去水分，改为口径 / 数据 / 操作结果为主的业务描述。
- **展柜健壮性修复（2026-12-30 第五次）**：① 旅行者天赋图标改为按 miao `CharImg.getImgs` 同规则取 `talentCons` 指向的 `cons-N.webp`（此前误找不存在的 `talent-e/q.webp`，导致七元素旅行者的元素战技 / 元素爆发图标空白）；② 圣遗物评分行严格按 1..5 号部位对齐，展柜里未装备或只装备部分圣遗物的角色（如 1 级提纳里）不再因缺件导致渲染报错、面板点不出来：缺件部位显示「未装备」占位行，有效词条区提示「尚未装备圣遗物」，发展方向给出先补齐五件的建议；无武器角色自动省略装备区并顺延分节编号，无被动的新手武器显示说明文字。
- **武器展示居中修复（2026-12-30 第六次）**：武器卡左侧展示格原先的自动网格轨道被 210px 光环撑宽到 188px 列之外，导致所有角色的 182px 武器图标与光环都向右偏约 11px；现将展示格网格轨道锁定为 100% 列宽并双向居中，武器图标与光环严格以 188px 展示列正中为圆心叠放，网页与 2× 导出位置一致（全部 262 把武器图标外接框居中检查 0 偏心）。
- **miao 原版面板 1:1 复刻（元素/内容不变）**：按 miao-plugin `profile-detail` 模板与 CSS 逐块复刻——元素官方背景整图 + splash 头部立绘（原版同几何裁切，左全身 + 右特写）、角色名 / UID / 等级 / 命座徽标 / 好感、100px 天赋圆图标（命座加成金标 / 满级皇冠）、属性行（权重 + 白值 + 绿值）、命座六图标、总分 + 评级 + 评分规则 + 词条 eff 九宫格、武器卡（精炼 / 等级 / 攻击 / 技能描述）、五件部件卡（部件名 / 单件分 / 评级 / 强化等级 / 主副词条含 eff 与 roll 箭头）、伤害计算表、底部品牌署名。
- **玩家信息条**：面板顶部展示玩家头像 / 昵称 Lv / 个性签名 / 当前深渊层数（X-Y，来自 Enka）/ 世界等级；角色行保留 UID / 等级 / 命座 / 好感。
- **站街 / 进战面板切换**：触发型自增益单独预览——安娜丝塔夏工具条有「进战面板 · +40%攻击 / +48%暴伤」按钮，点击后面板同时叠加施放 E 后「荣勋」暴伤 +48%（4×12%，与 miao `calc.js` 同口径）与「银昼」被动「白冕的遗礼」攻击力 +40%（按武器精炼现算），站街 2,639.5 / 178.3% 变为进战 3,018.0 / 226.3%，下方注明「站街 → 触发后」并重算伤害表；换掉「银昼」后只保留荣勋暴伤。面板核对始终按站街值与 Enka 实测对照。
- **历史快照对比（重点）**：每次 UID 读取成功后，自动把展柜每个角色的站街面板 / miao 总分 / 有效词条 / 五件圣遗物逐件记录存到本机浏览器（localStorage，不上传），并在读取区顶部金色「历史快照」卡片中与上一份快照对比——六项变化卡（miao 总分、有效词条、暴击率、暴击伤害、攻击力、元素精通，带涨跌色）、逐部位差异（换件 / 强化 / 主词条 / 副词条 / 单件分变化，以及角色等级、命座、武器精炼与等级、毕业档位）、可切换指标（总分 / 爆伤 / 暴击 / 攻击 / 有效词条）的走势图、全部历史表（可单条删除或清空本角色）；内容完全没变时不新增重复记录，只更新「最近核对时间」并标注「本次核对无变化」；每角色最多保留最近 40 条。
- **展柜总览卡片墙**：展柜角色渲染为头像卡片（头像 / 名字 / Lv / 命座 / miao 总分 / 评级 / 毕业档 / 暴击 / 爆伤 / 攻击），按 miao 总评排序，当前选中高亮，点击卡片直接切换下方角色面板。
- **双暴配平与词条敏感度**：按「期望伤害 ∝ 主属性 × (1 + 进战暴击 × 爆伤) × (1 + 增伤)」计算 +1% 暴击 / +1% 爆伤 / 各 1 条暴击、爆伤、主属性、精通词条的边际收益，并按 1 : 2 给出配平建议与双条进度条；自动面板下方与手动 03 区均展示。
- **方案 A / 当前 对比（换装模拟）**：手动区「设为方案 A（对比用）」记住当前配装，之后修改任意词条 / 主词条 / 武器 / 命座，03 区实时显示与方案 A 的六项差异与逐件变化，可一键清除。
- **多 UID 档位 + 配装 JSON**：查询栏「已存 UID」下拉自动记住用过的 UID 与昵称并一键切换；手动配装支持导出「角色名_配装.json」与导入恢复。
- **伤害表目标等级可调**：工具条「目标」下拉可在 90 / 100 / 103 / 110 级间切换（默认 103，与原版 miao profile 口径一致），按新等级重算伤害表防御乘区（星烁反应类伤害按 miao 引擎口径不计防御，数值不随目标等级变化；默认 103 口径下的 oracle 逐行比对仍零误差）。
- **流派选择**：玩家信息条上的「流派·推荐 ⇄」胶囊（点击循环）与工具条下拉可切换 推荐（miao 原版权重）/ 输出 / 辅助 / 生存，单件分、总评、评级、评分规则标题与词条权重实时重算（默认 miao，与官方口径完全一致）。
- **自有品牌图标**：自绘 logo（青绿渐变圆角方块 + 金色四角星 + 右下对勾小圆章）用于网页 favicon、面板顶栏与底部署名。
- **字体**：全站使用干净的无衬线英文栈 `"SF Pro Display", "SF Pro Text", -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI Variable", "Segoe UI", "PingFang SC", "Microsoft YaHei UI", sans-serif`，所有数字 / 评分 / 时间 / 词条数值用等宽数字栈 `"SF Mono", ui-monospace, "JetBrains Mono", "Cascadia Mono", Consolas, Menlo, monospace` + `font-variant-numeric: tabular-nums` 对齐；导出长图同样生效。内嵌 MiSans / Manrope 仍保留在单文件资源中供旧版兼容（原 fontTools 子集化 woff2，`fonts_dl/` 存原始 TTF，MiSans 免费商用许可 / Manrope OFL 1.1）。
- **伤害计算内容一致**：伤害表不是视觉模仿——逐行移植 miao 原版 dmg 引擎（`DmgCalc/DmgAttr/DmgBuffs/DmgMastery/DmgCalcMeta` + 武器/套装/133 份角色 `calc.js`），目标 103 级与原版 profile 默认一致；oracle 脚本直接运行原版核心文件（真实 lodash + 原版 Meta/Format/Weapon/ArtifactSet）同输入逐行比对**零误差**。页内不显示任何 QQ 机器人命令提示文案。
- **角色官方图**：splash 与元素背景 / 天赋框 / 命座图标等全部取自 miao-plugin 自带官方资源，压缩内嵌单文件（129 角色全覆盖，旅行者按元素兜底），离线可用、导出无跨域问题。
- **一键面板长图导出**：「保存为图片」用内嵌 html2canvas 把整张面板（含背景图、自动隐藏操作按钮）导出为单张 PNG 长图，文件名含角色名与总分，分享只需一张图。
- **展柜多角色单独查看**：下拉按 miao 总评排序（选项带分数与毕业档），一次只看一个角色。
- **Enka 精确载入**：点「载入手动微调」把游戏真实数据载入手动查询面板，结果与自动分析完全一致；修改任意输入后转为手动估算口径。
- **手动模式**：125 名角色（含旅行者 7 元素）离线可用，自选武器 / 精炼 / 命座 / 套装 / 词条，实时面板 + 评分 + 毕业 + 提升方向。
- **显示与游戏一致**：词条显示值采用游戏内同款舍入（百分比 1 位小数、整数取整、四舍五入），悬浮查看服务器精确值；面板与评分内部始终按精确值计算。

## 快速开始

需要 Python 3（仅标准库）。

| 平台 | 操作 |
| --- | --- |
| Windows | 双击 `查询角色面板工具.exe`（免 Python、独立应用窗口，推荐）；或双击 `启动服务.bat`（需 Python 3，有控制台、浏览器里打开）。本地服务在 http://127.0.0.1:8765/ |
| macOS / Linux | `python3 server.py`，浏览器打开 http://127.0.0.1:8765/ |

在 00 区输入 9 位 UID →「绑定并自动分析」。

> `查询角色面板工具.exe` 是单文件版（`--windowed`，不弹任何控制台窗口）：内嵌整份页面与 Python 运行环境（约 52 MB），不用装 Python，可单独拷到任意目录使用。启动后用 Edge / Chrome 的**应用窗口模式（`--app`）**打开一个独立窗口：没有标签页、地址栏、工具栏，只有标题栏（品牌图标 +「查询角色面板工具」）和窗口本身，任务栏是独立窗口；默认窗口约 1440×920 居中（Edge/Chrome 已在运行时沿用其应用窗口尺寸）；沿用系统默认的 Edge / Chrome 配置，之前在浏览器里保存的 UID、历史快照在独立窗口里直接可见（同一份本地数据，不用重新绑定）。已有一个本工具在运行时再次双击只会再开一个应用窗口指向已运行页面（不会重复起服务）；**关闭工具窗口约 5 秒后后台服务自动退出**（刷新、多开窗口不会误退）；机器上没有 Edge / Chrome 时回退默认浏览器打开（同样自动退出）；启动失败（端口占满等）用系统消息框提示，日志在 `%LOCALAPPDATA%\GenshinArtifactTool\launcher.log`。
> 直接双击 `查询角色面板工具.html` 也能手动查询，但 UID 查询需要本地服务转发 Enka 请求（浏览器跨域限制），页面会给出提示。
> 服务只监听 127.0.0.1、只转发 enka.network；UID 只存在本机浏览器，不上传。

### 展柜限制（重要）

Enka.Network 只返回游戏内「角色展柜」展示的角色（最多 8 人），并非账号全部角色。展柜外的角色：在游戏内「资料 → 角色展示」放进展柜后点「更新面板」（可分批更换），或在 01 手动选择录入。角色详情需设为公开。

## 评分与毕业口径

- **单件分**：0–70，五件相加满分 350。
- **圣遗物评级**（按五件平均分）：D<7 · C<14 · B<21 · A<28 · S<35 · SS<42 · SSS<49 · ACE<56 · MAX。
- **毕业档位**（按 miao 总评）：<175 未毕业 · 175 及格 · 210 小毕业 · 245 大毕业 · 280 极限毕业。
- **参考指标**：双暴分（面板暴击×2+爆伤，180/200/240/260）、有效词条（权重>0 的副词条折算，18/24/30/35，上限 45）。
- 面板含 2 件套静态与角色静态被动；触发型特效 / 队友 Buff 不进站街面板。

## 数据为什么准

1. 副词条不用 Enka 的四舍五入显示值，而是按 `appendPropIdList` 的 roll ID 查精确值表还原（如精通 18.65 而非 19）。
2. 主词条直接取 Enka 服务器精确值（比 miao 本体的近似公式更准）。
3. 等级 / 突破边界按 miao `calcPromote` 区间语义（Lv80 → 5 突），并使用 Enka 显式 promote。
4. 套装名用套装索引（itemId//1000）全覆盖识别；低星套装 2 件套效果完整（冒险家生命+1000、战狂暴击+12、教官精通+80 等）。
5. 面板 = 角色成长 + 武器 + 圣遗物 + 2 件套 + 静态被动，与 fightPropMap 逐项核对；真实 UID 验证最大偏差 <0.04（仅来自 miao 成长表两位小数舍入）。

## 从源码构建

仓库已包含生成好的 `data.json` / `rules.js` / `loc.json` 与成品 `查询角色面板工具.html`，克隆后可直接运行，无需重新构建。如需更新数据（例如 miao-plugin 新增角色 / 武器）：

```bash
# 1. 准备 miao-plugin 源码（AxiuCN fork，含最新角色数据）
git clone https://github.com/AxiuCN/miao-plugin.git miao-plugin

# 2. 抽取静态数据 -> data.json / rules.js（默认读 ./miao-plugin，可用 MIAO_REPO 环境变量指定）
python extract.py

# 3.（可选）重新生成角色官方图资产 char_imgs.json（需 Pillow；读取 miao-plugin 自带官方图，压缩内嵌）
pip install pillow
python build_char_imgs.py

# 4.（可选）打包 miao 伤害引擎 engine.js（lodash/Format/Meta shim + 原版 dmg 模型 + 武器/套装/角色 calc.js）
python build_engine.py

# 5.（可选）生成面板图像/贴纸/字体资产 assets.json（需 Pillow + fonttools/brotli；读取 fonts_dl/ 原始字体做子集）
pip install fonttools brotli
python build_assets.py

# 6. 拼装单文件 HTML（缺省输出到当前目录，第一个参数可指定输出目录；自动内嵌 engine.js / assets.json / char_imgs.json / html2canvas.min.js）
python build.py
```

`char_imgs.json`（129 角色压缩立绘）、`engine.js`（伤害引擎）、`html2canvas.min.js`（导出组件）与 `fonts_dl/`（原始字体：MiSans Regular / Semibold / Bold + Manrope 可变字体）已随仓库提供；`assets.json`（面板立绘/图标/贴纸/字体子集，约 54MB）体积较大**不入库**，需要时执行第 5 步再生（武器图标为 448px 缩放锐化版、圣遗物图标为 256px 原分辨率）。只想换字体或贴纸而不重做 300+ 图标时，可在已有 `assets.json` 的基础上用 `FONTS_ONLY=1 python build_assets.py` 快速路径；只重建字体子集用 `python build_fonts.py`，只重建武器（448px 去底噪 / 居中 / 外圈羽化）或圣遗物图标用 `MIAO_REPO=<miao仓库> python build_icons.py [weapons|artis|all]`，只重建旅行者七元素命座 / 天赋图标用 `MIAO_REPO=<miao仓库> python build_icons.py trav`，只重建图标玻璃底板 / 武器光环 / 武器卡底图 PNG 用 `python build_plates.py`。成品 `查询角色面板工具.html` 已内嵌全部资产，克隆后无需执行第 3–5 步即可直接运行。

### 打包 Windows 单文件 exe（可选）

```bash
pip install pyinstaller          # 打包工具；装有 Pillow 时 build_exe.py 会自动从成品 HTML 提取品牌 logo 生成 exe 图标
python build_exe.py              # 生成 ./查询角色面板工具.exe（约 52 MB，默认输出到仓库目录）
python build_exe.py --out "D:/桌面/查询角色面板工具"   # 指定输出目录
```

`launcher.py` 是 exe 的入口（内嵌页面本地服务 + `/api/enka` 转发 + 端口顺延 8766-8770 + 重复启动检测 + 应用窗口 + 页面心跳自动退出，只用标准库）：用 Edge / Chrome 的 `--app=<url>` 应用窗口模式打开独立窗口（沿用系统默认浏览器配置——与浏览器里打开共享 localStorage，不指定 `--user-data-dir`；带 `--window-size/--window-position/--no-first-run/--disable-background-mode/--disable-features=msEdgeOnRamp,msEdgeFRE`；找不到 Edge / Chrome 时回退默认浏览器）；托管页面时在 `</body>` 前注入约 0.8 KB 的在场脚本（缩短窗口标题为「查询角色面板工具」+ `/__hello`、`/__heartbeat`、`/__bye`、`/__wake` 心跳），最后一个页面关闭约 5 秒后自动 `shutdown`（心跳 150 秒超时兜底窗口被强杀/浏览器崩溃；第二个实例会先 `/__wake` 把待退出的服务推迟 30 秒再开窗口）；HTML 文件本身不改动，另提供 `/favicon.ico`（读内嵌 `app.ico`）。`build_exe.py` 调用 PyInstaller `--onefile --windowed --add-data`（GUI 子系统，不弹黑框）把 `launcher.py`、成品 `查询角色面板工具.html` 与品牌图标 `app.ico` 打成一个 exe，并写入版本信息（1.2.0.0）与品牌图标。exe 体积大**不入库**（`.gitignore` 已忽略 `build/`、`dist/`、`*.exe`）；需要 `--no-browser`（或环境变量 `TOOL_NO_BROWSER=1`）时不打开任何界面只跑服务、`--browser`（或 `TOOL_FORCE_BROWSER=1`）跳过应用窗口直接用默认浏览器，`TOOL_TIMING=1` 把启动耗时写进日志，`TOOL_DEBUG=1` 记录每个 HTTP 请求，`TOOL_NO_AUTOEXIT=1` 关闭自动退出，`TOOL_NO_MSGBOX=1` 不弹错误框，便于自动化测试。

## 验证脚本（Node.js ≥ 22.15）

oracle 对照需要 miao-plugin 源码（`./miao-plugin` 或 `MIAO_REPO` 环境变量）：

```bash
# 9 组 oracle 用例（与原版 ArtisMark 数值逐件一致）+ 131 组全角色/元素冒烟
node verify/compare.mjs

# 真实 Enka 数据端到端：面板 vs fightPropMap 零误差 + 评分 vs 原版 ArtisMark
node verify/enka_check.mjs <9位UID>

# 独立复刻面板算法的交叉核对
node verify/panel_check.mjs <9位UID>

# 伤害表端到端：移植引擎对真实 Enka 数据输出伤害表（可与 miao 面板参考值核对）
node verify/dmg_check.mjs <9位UID|enka.json>

# 真 oracle：直接运行原版 dmg 核心（真实 lodash + 原版 Meta/Format/Weapon/ArtifactSet），与移植引擎逐行比对
MIAO_REPO=<miao仓库> node verify/dmg_oracle.mjs <9位UID|enka.json>

# 无头截图 + 导出长图管线验证（需本机 Edge/Chrome 与本地服务；verify 下 npm i puppeteer-core）
node verify/shot.mjs [uid] [页面URL]
```

`enka_check` / `panel_check` 也接受本地 Enka JSON 文件路径代替 UID（离线复现）。

## 目录结构

```
查询角色面板工具.html  成品单文件页面（样式/数据/算法/角色官方图/导出组件内嵌，离线可用）
查询角色面板工具.exe   Windows 免 Python 单文件版（无控制台窗口，双击弹出独立应用窗口；内嵌页面 + 运行时；build_exe.py 生成，不入库）
server.py             本地服务：静态托管 + /api/enka 转发（仅标准库；端口被占顺延 8766-8770）
launcher.py           exe 入口：内嵌页面本地服务 + /api/enka 转发 + 重复启动检测 + Edge/Chrome 应用窗口 + 页面关闭自动退出（仅标准库）
build_exe.py          调用 PyInstaller 把 launcher.py + 成品 HTML 打成单文件 exe（--out 可指定输出目录）
启动服务.bat           Windows 一键启动（需 Python 3；免 Python 请用 exe）
使用说明.txt           面向使用者的详细说明
app.template.html     页面模板（UI + 面板/评分/Enka 解析全部逻辑）
build.py              模板 + 数据 + 图片资产 + html2canvas -> 单文件 HTML
extract.py            从 miao-plugin 抽取静态数据
build_char_imgs.py    从 miao-plugin 官方图生成压缩立绘资产（需 Pillow，一次性）
char_imgs.json        129 角色压缩官方立绘 base64（生成物）
build_engine.py       打包 miao 原版伤害引擎 -> engine.js（一次性）
engine.js             伤害引擎（原版 dmg 模型逐行 + shim + 133 份角色/武器/套装 calc.js，生成物）
build_assets.py       生成面板立绘/图标/品牌标/字体子集/底板资产（需 Pillow + fonttools，一次性）
build_fonts.py        仅重建字体子集（MiSans / Manrope → assets.json）
build_icons.py        仅重建武器（改用 miao-plugin 官方完整立绘 gacha.webp：按 alpha 外接框裁切、预乘 alpha LANCZOS 缩放到 448px 方画布居中，不裁边 / 不羽化 / 不模糊，无 gacha 的少数武器回退 icon.webp）、192px 圣遗物图标（裁到 alpha 外接框后居中统一留白，5 个部位视觉居中）、旅行者七元素命座与天赋图标（源图来自 miao-plugin 资源目录；可传 weapons/artis/trav/all）
build_plates.py       仅重建圣遗物玻璃底板 / 武器氛围光环 / 武器卡底图（备用）PNG（写入 assets.json 的 ui）
build_frame.py        旧版金框 PNG 生成器（保留兼容，当前版式已不再引用）
fonts_dl/             原始字体 TTF（MiSans Regular / Semibold / Bold + Manrope 可变字体，供 build_assets.py / build_fonts.py 子集化）
assets.json           立绘/命座/天赋/武器/部件图标 + 贴纸 + UI 雪碧图 + 字体子集 base64（生成物，不入库，build_assets.py 再生）
html2canvas.min.js    面板导出长图组件（MIT，html2canvas 1.4.1）
data.json             角色/武器/套装/精确值表/权重等静态数据（生成物）
rules.js              78 份角色评分规则（生成物，源自 miao-plugin artis.js）
loc.json              套装名等本地化映射（生成物）
verify/               oracle 对照与真实数据验证脚本
```

## 数据来源与致谢

- [miao-plugin](https://github.com/TimeBubbles/miao-plugin)（MIT，Copyright (c) 2023 Yoimiya）及 [AxiuCN fork](https://github.com/AxiuCN/miao-plugin)（对齐 commit `285c22e`，2026-12-23）：角色 / 武器 / 圣遗物数据、精确值表、评分算法与角色规则。原始许可证文本见 [NOTICE](NOTICE)。
- 字体：[MiSans](https://hyperos.mi.com/font)（小米，免费商用许可）、[Manrope](https://fonts.google.com/specimen/Manrope)（SIL Open Font License 1.1）；页面内为子集化 woff2，原始 TTF 见 `fonts_dl/`。
- 面板版式参照小黑盒（Heybox）原神角色面板的信息层次与栅格，仅作设计参考，未使用其任何代码、图标或美术素材。
- [Enka.Network](https://enka.network)：UID 公开展柜数据 API。
- [html2canvas](https://github.com/niklasvh/html2canvas)（MIT）：面板导出长图。
- 角色官方名片图 / 立绘为《原神》游戏美术资产，© HoYoverse / 米哈游，随 miao-plugin 资源分发；本仓库仅压缩内嵌用于粉丝工具展示，**不属于 MIT 授权范围**，请勿用于商业用途。
- 《原神》为米哈游（HoYoverse）旗下产品。本项目为非官方粉丝工具，与米哈游无关。

## 许可证

[MIT](LICENSE)。衍生自 miao-plugin 的数据与算法遵循其 MIT 许可（见 NOTICE）。

## 免责声明

本项目仅读取玩家自愿公开的展柜数据，不涉及账号凭据、不修改游戏数据、不与游戏服务器交互。评分与毕业档位为社区参考口径，不构成任何官方标准。