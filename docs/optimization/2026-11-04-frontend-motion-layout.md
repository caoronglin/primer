# 前端动效 / 互动逻辑 / 排版优化（Ant Motion 语言）

- 日期：2026-11-04
- 状态：**已实施**，门禁与真实浏览器截图见 §5
- 基线提交：`e46dd0e`（`main`，工作树干净）
- 范围：仅前端壳层与展示层。**未改动**任何科学判据：Tm 模型、3′ 规则、评分常数、默认参数、API 载荷与坐标语义全部保持不变。

## 1. 目标

Issue #22 要求「进一步优化前端：动效、互动逻辑、页面排版」。参考
[motion.ant.design](https://motion.ant.design/components/tween-one-cn)、
[动效基础](https://motion.ant.design/language/basic-cn) 与
[Ant Landing 的排版节奏](https://landing.ant.design/index-cn)，做三件具体的事：

1. **动效**：统一时长为 120/200/300ms、缓动为 Ant 的两条曲线；用「一个连续对象在动」替代「两个对象淡入淡出」。
2. **互动逻辑**：导航可扫读、可预测；移动抽屉有完整键盘闭环；窄屏头部不溢出。
3. **排版**：所有工作区共用一套容器宽度、间距与标题节奏，切页时内容不再左右跳动。

明确不做：新增依赖（不引入 `antd-motion` / `framer-motion`）、新增页面、新增顶级导航、无数据图表、
装饰性动画。整轮前端代码 gzip 增量 **+5,269 B**（上限 15,360 B）。

## 2. 动效层

| 项 | 之前 | 现在 |
|---|---|---|
| 页面切换 | 无过渡，内容瞬间替换 | `[data-page-transition]` 包裹并按 view 设 `key`，300ms `page-enter`（opacity + 6px 上移） |
| 导航选中 | 2px 左边框挂在当前行，切换时整行左右位移 2px | `.nav-indicator` 是独立元素，`top` 上做 transform 过渡，**滑动**到新行 |
| 卡片入场 | 无 | `Reveal`：`index × 24ms`，上限 8 档（192ms），帮助页步骤/主题/证据卡启用 |
| 指标数字 | 直接替换文本 | `AnimatedNumber`：300ms 计数，终值精确；`prefers-reduced-motion` 直接落值 |
| 加载占位 | 居中 spinner + 居中骨架 | `LoadingShell` 复刻「左表单 / 右结果」两栏形状，`.skeleton` 微光 |
| 进度 / 悬停 / 按压 | 已有 | 沿用；统一到 `--ant-motion-*` 变量 |

关键取舍：

- **只动画入场，不做退场。** 退场动画会把上一页留在屏幕上 300ms，用户已经点下一项了。
- **延迟有上限。** 四十张卡片的列表不能让最后一张晚 1 秒出现；`Math.min(index, 8)` 之后同时出现。
- **减弱动效是双保险。** theme.css 里本来就有 `prefers-reduced-motion` 覆盖 CSS 动画，
  新增的 JS 动画（`AnimatedNumber`）通过 `useMediaQuery` 读同一个媒体查询，否则只有一半动效被关掉。
- **数字对读屏和测试仍然是真值。** 计数过程中 DOM 里是中间帧，落定后是精确整数/一位小数，不存在 `NaN`。

## 3. 互动逻辑

1. **导航分组**：`NAV_GROUPS = ["design", "evidence", "resources"]`，
   条目带 `navGroup`。侧栏渲染 `role="group"` + `aria-label`（设计 / 评估 / 资料），
   折叠态去掉标题（图标栏没有空间放标题，标题只会变成一条竖线）。
   按钮仍是 `aria-current="page"`，分组只提供扫读结构，不新增键盘停靠点。
2. **移动抽屉闭环**：遮罩按钮 `Escape` 关闭并**把焦点还给** `#workbench-nav-toggle`；
   触发按钮带 `aria-expanded` / `aria-controls="workbench-navigation"`；点遮罩关闭同样归位焦点。
   之前关闭后焦点留在已被卸载的遮罩上，键盘用户会掉到 `<body>`。
3. **窄屏头部**：语言 / 使用说明 / 调色盘收进「更多工具」菜单（`aria-haspopup="menu"`，
   `Escape` 关闭并归位焦点，点外部关闭）。320px 头部此前七个图标按钮会溢出。
4. **当前序列 chip**：显示文件名并可一键清除（`onSequenceUpload("", "")`），
   不再让用户去猜「到底加载了什么」。
5. **活动视图 store**：`useActiveView`（`useSyncExternalStore`）由 `App` 写入，
   `Sidebar` 读取。滑动指示条需要知道「壳层正在显示什么」，而 hash 与状态在切换瞬间会不一致一帧。

## 4. 排版

- 新增 `.page-shell`：`max-width: var(--shell-max-width)`（1680px）+ 统一 gutter（0.75 / 1.25 / 1.5rem）
  + 竖向节奏（`> * + * { margin-top: 1rem }`）。
- 接入 13 个面的最外层容器：单/多引物设计、环状扩增、模板库、特异性、质量复核、热力学、
  克隆检查、合成优化、任务历史、参数模板、甲基化、使用帮助。
  之前单设计页与批处理页用 `max-w-[1680px]`、克隆/任务/模板 `max-w-5xl`、帮助 `max-w-6xl`、
  其余 `p-6` 无宽度限制 —— 同一壳层内左边界最多差 200px。
- `.prose-measure`（72ch）留给长文本阅读区；工作区仍可用栅格分栏。
- `.section-heading` 统一「小标题 + 说明」的字号/间距，避免每个页面各写一套。

## 5. 验证

| 项 | 命令 | 结果 |
|---|---|---|
| 前端全量 | `pnpm run test:run --pool=threads --maxWorkers=1` | **667 → 687 passed / 92 files, exit 0** |
| Lint | `pnpm run lint` | exit 0 |
| 构建 | `pnpm run build` | exit 0 |
| 预算 | `node scripts/check-frontend-budget.mjs` | code gzip **+5,269 B**（limit 15,360）**OK** |
| 资源同步 | `node scripts/sync-web-assets.mjs` + `git diff` | 41 个资源已同步，无残留差异 |
| 后端 | 未改动 | **未验证**（本轮不涉及 Python / API） |

新增测试（先失败后通过）：`useMediaQuery`（3）、`motion`（5，含 reduced-motion 与计数落定）、
`SequenceMetrics`（3）、`App` 导航分组（3）与页面切换/抽屉 Escape（2）、
`Header` 紧凑工具菜单与序列 chip（4）。改写 2 项既有断言：导航改为分组结构、
选中态从 `border-l-2` 改为 `data-nav-active` + 滑动指示条。

真实浏览器（Chromium 153 headless，`frontend/dist` 由 `python3 -m http.server` 托管，
**不含后端**，API 请求 404 属预期）：

- 1440×900 展开态：设计 / 评估 / 资料三组可见，选中行高亮，指示条落在选中行。
- 从「热力学检查」切到「任务历史」：指示条 `top` 由 514.84px → 487.77px 连续变化，
  `data-nav-group-active` 转移到 `resources`。
- 390×844：头部无横向溢出（`scrollWidth === innerWidth`），工具收进「更多工具」。
- 抽屉打开 → 遮罩上按 `Escape` → 抽屉关闭且 `document.activeElement.id === "workbench-nav-toggle"`。
- `prefers-reduced-motion`：CDP `Emulation.setEmulatedMedia` 设为 `reduce` 后，
  `[data-reveal]` 与 `[data-page-transition]` 的计算 `animation-duration` 均为 `1e-05s`，
  帮助页 15 个 `[data-reveal]` 卡片全部落定可见、无内容缺失。
- 未验证：Safari/Firefox、屏幕阅读器分组朗读、后端联调下的任务轮询。
  **CI**：PR #25 提交后本仓库最新构建记录仍是 `pull_request` #24（`fix/issue22-audit-defects`，success），
  #25 的流水线在归档时尚为 pending；`main` 上最近两次 push 构建为 `error`。因此本记录只声明本地命令结果，
  不声明远端 CI 通过。

## 6. 风险与回滚

- 风险：`page-shell` 改了 13 个页面的外层容器，窄屏下 gutter 由 1rem 收为 0.75rem（更紧、不溢出）；
  帮助页 `max-w-6xl` 放宽到 1680px，卡片栅格不变（`md:grid-cols-2`），不会变成一行七列。
- 回滚单元：
  1. 互动/结构：`Sidebar.jsx` + `navigation.js` + `App.jsx` + `useActiveView.js`；
  2. 动效：`shared/components/motion/` + `shared/lib/timing.js` + theme.css 中
     `page-enter` / `reveal-enter` / `.nav-indicator`；
  3. 排版：`.page-shell` 工具类与 13 处 `page-*` 差量。
  三者互不依赖，可分别回退。
