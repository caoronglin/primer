# 全栈优化方案：前端 / 后端 × 性能 / 安全 / 功能 / UI-UX

> 日期：2026-11-04
> 状态：**设计提案 / 未实施**。本轮只产出方案与优先级，不改运行时代码、不改科学判据、不触发发布。
> 状态：**设计提案**；提案本身不含运行时代码。**落地进度（2026-11-04 更新）**：§8 阶段 1 的 **B-S1-1 / B-S1-2 / B-S1-3 已实施并有验收记录**，见 [阶段 1 安全硬化](2026-11-04-security-hardening-phase1.md)；其余条目仍为提案，未实施、未验证。本轮整体不改科学判据、不触发发布。
> 基线提交：`a103395`（`main`，工作树干净）
> 触发：Issue #30「结合整个仓库的情况，给出前后段优化方案，要详细的，包括性能、安全、功能、UI/UX」
> 证据口径：`源码确认`＝当前工作树源码/配置可直接读到；`文档确认`＝仓库已有验收记录；`未验证`＝需压测/浏览器/真值实验，本轮不具备条件。**任何优化收益数字本轮一律不写**。
> 关联：[AGENTS.md](../../AGENTS.md) · [lean PLAN](../roadmap/2026-10-09-PLAN.md) · [审计 gaps](2026-10-09-code-audit-ci-gates.md) · [剩余缺口](remaining-gaps.md) · [容量约束](../operations/capacity-and-runtime.md) · [安全边界](../../SECURITY.md)

---

## 0. 怎么读这份方案

这个仓库不是"待优化"状态，而是**已经过 75 轮定向优化**：后端全量约 1950 passed、前端约 687 tests / 92 files、依赖已迁到当时最新稳定版（React 19.3.1 / Vite 8 / pnpm 12 / Python 3.14）、CI 有 smoke / 科学消融 / 真实 Bowtie B1 / Docker / 跨平台包门禁。上传、索引、gene CDS、队列、SSE、gzip、动效、排版、无障碍键盘都各有专门验收记录。

所以本方案的价值不在"再列一遍通用最佳实践"，而在三件事：

1. **先把已经做过的事钉死**，避免重复施工（§1）；
2. **从仓库自己的「仍开放」清单里挑出真正能做、且符合简约约束的项**（§3–§7）；
3. **把每条建议写成可验收、可回滚、有证据等级的一张卡**，而不是"建议加缓存 / 建议加限流"。

全文遵守 [PLAN §0](../roadmap/2026-10-09-PLAN.md) 的硬约束，尤其：

- **K01 简约是验收项**：不加数据库、消息队列、微服务、第二套 UI、新框架、新 worker 类型；
- **K03 科学阈值冻结**：Tm 模型、3′ 规则、评分常数、默认阈值一律不碰，需要独立设计与真实参考验证；
- **K04 不伪造证据**：`not_screened` / `unavailable` / 截断 / 失败绝不显示为 `pass`；mock 不替代真实 BLAST/Bowtie；
- **K08 文档状态真实**：已实施 / 部分验证 / 未验证 / 已取消严格区分；
- **K11/K12**：不把 mock 当真实引擎，不跳过失败门禁。

> 本方案**不含任何已测得的加速比**。历史记录里的数字（如 gene CDS 30×、summary 5.5×）只代表当时的工作树与数据集，不作为本提案的预期收益。任何一条落地前都要按 AGENTS.md 的口径重新测 P50/P95 并留回滚单元。

---

## 1. 现状盘点：已经做了什么（不要重复）

| 维度 | 已闭环 | 证据 |
|---|---|---|
| 后端·性能·上传 | 分块单遍流式、有界并发（4）、chunk 重试、单遍哈希/校验融合、gzip 中段损坏修复、并发响应隔离 | plan.md §28/§29/§33/§44；[round22](2026-10-18-round22-upload-chunk-concurrency.md) |
| 后端·性能·索引 | FASTA 校验缓存（TTL 可配、LRU、负缓存）、字节偏移窗口索引、特征分区流式/列式、类型目录惰性 + partial 复用 + 失败负缓存、summary 列表视图 | plan.md §46–§58；[round36](2026-10-18-round36-feature-json-partition-stream.md) |
| 后端·性能·gene CDS | 三次→两次→单次扫描、列式存储、按行数切 two-pass 内存预算、HTTP/SSE/并发 E2E | plan.md §59–§63；[round39](2026-10-18-round39-gene-cds-columnar.md) |
| 后端·性能·传输 | 远程 gzip（loopback 豁免）、413 ASGI 层拦截且带 CORS、`Retry-After` 429、SSE 有界队列 | plan.md §37/§44/§66；[round49](2026-10-18-round49-memory-rtt-gzip-10k.md) |
| 后端·安全 | CORS 白名单（拒绝 `*` + 凭据反射）、`settings` 单一配置源、目录 0700、解压炸弹双上限、zip-slip 校验、 genome id 哈希校验、job owner 能力隔离、CSV/XLSX 公式注入转义、无 eval/exec/pickle/yaml.load/shell=True | plan.md §2/§3；[SECURITY.md](../../SECURITY.md)；`settings.py` / `export_service.py` / `uploads.py` |
| 后端·正确性 | S0 `screen_specificity` 显式 opt-in、`AppError` 构造修复、本地目录 422、导出下载/i18n 替换 | [S0 契约](2026-11-03-s0-screening-contract.md) · [AppError](2026-11-04-apperror-and-frontend-defects.md) |
| 前端·性能 | 路由级 `React.lazy`、Vite vendor 分包（react/tanstack/forms/icons）、bundle 预算 15 KiB 增量、静态资源 `immutable` 一年缓存、大文件分片 + 有界并发 | `App.jsx` / `vite.config.js` / `hooks.js` / `check-frontend-budget.mjs` |
| 前端·UI/UX | Ant Motion 统一动效（120/200/300ms、`prefers-reduced-motion` 降级）、导航三组 + 滑动指示条、移动抽屉键盘闭环、390px 无溢出、`.page-shell` 统一容器、两栏骨架 | [前端动效/排版](2026-11-04-frontend-motion-layout.md)（PR #25） |
| 前端·健壮性 | `ApiError.retryAfter`、HTTP-date + 服务端校时、batch/outward 429 倒计时退避、`useJobEvents` SSE 终态保护 | [round45](2026-10-18-round45-retry-after-client.md) · [任务退避](2026-11-02-job-submit-retry-after.md) |
| 横切 | `X-Request-ID` / `X-Response-Time` / 慢请求告警、任务 TTL/条数清理、数据卷 `read_only` + `tmpfs` + `cap_drop` + `pids_limit` | `logging.py` · `docker-compose.yml` |

**结论**：本提案不重写、不加框架、不"再优化一遍上传/索引"。剩下的空间集中在四类：**把「仍开放」的验证债补成事实**、**收口已确认的小的不一致**、**给"如果要对外部署"留一条安全硬化路径**、**按 PLAN 顺序推进尚未实施的功能阶段**。

---

## 2. 优先级总览

| 级别 | 含义 | 数量 | 主题 |
|---|---|---|---|
| **P0** | 正确性/证据债，先于任何打磨 | 1 | S1 真实 BLAST 科学真值（PLAN 已列，未实施） |
| **P1** | 已确认的不一致或硬缺口，小改动可收口 | 6 | 同步端点并发边界、批量页错配默认、安全响应头 / `/docs` 暴露、其它任务入口退避、键盘焦点两处、标准 INP 采集 |
| **P2** | 有明确触发条件才做，需先测量 | 8 | gzip 按载荷分流、类型目录后台预构建、小分区路径选择、RSS 硬预算、并发压测、屏幕阅读器/跨浏览器矩阵、跳页控件、实验模块真值 |
| **P3** | 候选/清理，需证明必要性 | 5 | i18n 拆分、巨型组件拆分、僵尸依赖清理、RT-qPCR/VCF 等 PLAN S3–S7、可观测性增强 |

按端 × 维度分布：

| | 性能 | 安全 | 功能 | UI/UX |
|---|---|---|---|---|
| **后端** | B-P1-1、B-P2-1/2/3/4 | B-S1-1/2/3 | F-P0-1、F-P1-1、F-P2-1、F-P3-1 | — |
| **前端** | U-P2-1、U-P3-1 | — | F-P1-2、F-P2-2 | U-P1-1/2、U-P2-2/3、U-P3-2 |
| **横切** | X-P2-1 | X-P2-2 | X-P1-1 | — |

---

## 3. 后端 · 性能优化方案

### B-P1-1 同步端点并发不受 `PRIMER_MAX_WORKERS` 约束

- **证据等级**：`文档确认` + `源码确认`。[capacity-and-runtime.md §2](../operations/capacity-and-runtime.md) 明写「同步 API 请求走框架 anyio 线程池（约 40），**不受** `PRIMER_MAX_WORKERS` 约束」，并标「未压测」。`app.py:lifespan` 已把 `loop.set_default_executor(get_io_executor())`，legacy 路由也显式用 `run_in_executor(get_io_executor(), ...)`；但 `api/v1/` 里用普通 `def`（非 `async def`）声明的端点由 FastAPI/Starlette 丢进 anyio 的默认线程池，与 `JobExecutor` 的车道预算是两套账。
- **问题**：40 个并发同步请求 × 每请求 `MAX_REQUEST_SEQUENCE_LENGTH = 10,000,000` 字符，理论上界约 400 MB 文本驻留（文档自己给的数）。队列车道限得住异步任务，限不住同步端点；这会绕过"有界并发"的整体意图。
- **建议**（两选一，先测量再定）：
  1. 把 CPU 密集的同步端点统一改成 `async def` + 显式 `run_in_executor(get_io_executor(), ...)`，与 legacy 路由同口径；或
  2. 在 `register_middleware` 加一个**可选**的有界信号量（`PRIMER_SYNC_CONCURRENCY`，默认保持现有行为），只作用于物化型解析端点，超限时返回 429 + `Retry-After`。
- **必须先做**：用仓库现有 TestClient + 并发脚本跑一次 413/429/RSS 基线，记录机器/版本/样本量/P50/P95。没有基线不改代码。
- **验收**：并发上限可被配置断言；超限返回 429 且不丢 `X-Request-ID` / CORS 头；既有 smoke/消融、后端全量、Ruff 全绿；`capacity-and-runtime.md` 的"未压测"改为实测记录（含"未验证"边界）。
- **回滚单元**：单个中间件/端点改动 + 一个新设置项；回滚即恢复 anyio 默认池。配置契约测试 `tests/test_config_contract.py` 需同步（新增变量要写进 README / `.env.example`）。
- **符合简约**：复用已有 `get_io_executor()`，不加新 worker/框架。

### B-P2-1 gzip 按载荷类型分流

- **证据等级**：`文档确认`。[round49](2026-10-18-round49-memory-rtt-gzip-10k.md) / [round51](2026-10-18-round51-coldcache-nicgzip-largecds-inp.md) 实测：列表类 JSON 压缩 1.5–4 ms 且 5–22×，2 MB DNA region 压缩 CPU 约 1.4 s、盈亏平衡约 8.7 Mbit/s；两轮都把「gzip 按载荷设阈值」列为**仍开放**。
- **问题**：`_RemoteOnlyGZipMiddleware(minimum_size=1024)` 当前对所有 ≥1 KiB 的非回环响应统一压缩，不区分"高重复小 JSON"和"低重复大序列文本"，后者在慢 CPU / 快网络上净亏。
- **建议**：按响应类型（或路由前缀）设最小阈值：JSON 列表/特征元数据沿用 1 KiB；`/region` 等序列文本类提高阈值或跳过。阈值做成设置项而非硬编码，默认不改当前行为。
- **验收**：真实网卡 + `trust_env=False` 对照，记录压缩比、服务端 CPU、`x-response-time`、跨载荷类型的 P50/P95；`Vary` 头正确；回环仍不压缩。
- **回滚单元**：中间件一处分支 + 一个设置项。

### B-P2-2 整轨道类型目录后台预构建

- **证据等级**：`文档确认`。[round35](2026-10-18-round35-histogram-partial-merge.md) 明确「无 partial 时整轨道首次 3.8–9 s、后台预构建」仍开放。
- **建议**：在**分片上传 finalize / 索引完成**后，用现有 `get_io_executor()` 车道排队一次低优先级类型目录预构建（不阻塞上传响应）；保留现有"缺失时惰性回退"路径不动。必须先定义"预构建失败/被删除/外部改分区"三种失效语义，负缓存已有（round34）可复用。
- **验收**：首次访问的 P50/P95 与"无预构建"基线对照；预构建失败不影响正确性；不增加新的常驻线程或 worker 类型。
- **回滚单元**：finalize 后的一段排队逻辑，删掉即回到惰性路径。

### B-P2-3 窗口索引 vs 全分区：按 seqid 大小选路径

- **证据等级**：`文档确认`。[round46](2026-10-18-round46-window-index-all-chromosomes.md) 全染色体对拍 20,125 次查询 0 不一致，但记下「小分区全分区更快（reference P50 窗口 1.90 vs 全分区 1.34 ms），chr1 才是窗口赢（15.2 vs 66.47 ms）」，且「路径选择策略未改代码」「顺序审计未并发」仍开放。
- **建议**：加一个基于分区字节数/feature 数的路径选择器，小分区直接读全分区，大分区走窗口索引；选择器只影响读取路径，不改存储格式与结果语义。补一次并发对拍（当前是顺序审计）。
- **验收**：全染色体对拍 0 不一致扩展到并发场景；小/大 partition 的 P50/P95 分别记录；输出逐键一致。
- **回滚单元**：`read_window_features` 里一个分支，回退常量即恢复"一律走窗口"。

### B-P2-4 gene CDS 峰值 RSS 硬预算 + 并发提取压测

- **证据等级**：`文档确认`。§61/§71 起多轮都写「峰值 RSS 仍随 CDS 行数增长（非硬 RSS 界）」「并发提取压测」仍开放；two-pass 已把 >500k 行库 RSS 降 33%（round51），但没有硬上界。
- **建议**：先用现有 `PRIMER_GENE_CDS_MAX_IN_MEMORY_CDS_ROWS` 落一次「按可用内存估算是否强制 two-pass」的判定（**只读估算，不改阈值语义**），再做多任务并发提取的 RSS/耗时压测。若压测显示车道的 `job_io_workers` 已足够隔离，就只补证据、不改代码。
- **明确不做**：为降内存再改列式存储或扫描次数（§37–§39 已多轮收敛，边际收益低、回归面大）。

### 后端·性能·不建议做

- **移除 thermo 全局 `RLock`**：capacity §3 明写它是进程级 scratch 状态的线程安全措施，"不要为了提速移除"。K03 边界，拒绝。
- **`uvicorn --workers N` / 多进程**：capacity §1 明写会破坏任务查询、去重、owner 与清理。K01，拒绝。
- **k-mer 预筛进生产**：[remaining-gaps.md](remaining-gaps.md) 明确「缺少更大数据收益与含 indel 的召回边界，尚不接入生产」。保持开放，先补证据，不进主线。

---

## 4. 后端 · 安全优化方案

先钉死边界：[SECURITY.md](../../SECURITY.md) 与 README 都声明这是**本地单用户、默认 `127.0.0.1`、无账号/鉴权/限流**，共享/公网部署必须前置带认证的 TLS 反代。因此**"给产品加登录/多用户/API key 认证"不在本方案范围内**（K01/K06）。下面只做「边界内可加固」与「边界外给清单」两类。

### B-S1-1 补一组安全响应头（事实性缺口）

- **证据等级**：`源码确认`。`app.py` / `logging.py` 当前只设置 `Cache-Control`、`X-Request-ID`、`X-Response-Time`；全仓库 grep 无 `Content-Security-Policy` / `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy`。
- **问题**：本地回环下影响有限，但一旦按 README 走反代暴露，缺少 `nosniff` / 点击劫持 / referrer 基线头；`X-Response-Time` 与 `X-Request-ID` 也会原样回给任何来源。
- **建议**：在 `register_middleware` 加一个**无依赖**的 ASGI/HTTP 响应头中间件，默认补 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`（SPA 无 iframe 需求）、`Referrer-Policy: no-referrer`，并为 `/docs`、`/redoc` 提供 `Content-Security-Policy` 基线。**必须与 CORS  outermost 顺序回归一起测**（413 响应要仍带 CORS 头，P2-1 的历史修复不能破）。CSP 只做报告式/宽松起点，不引入构建 nonce 体系。
- **验收**：TestClient 断言每个响应（含 413/404/429/静态资源/SSE）都带头；CORS 预检与 413 回归仍通过；前端 build/lint/资源对账不变；后端全量 + Ruff 通过。
- **回滚单元**：一个中间件，删掉 `add_middleware` 即恢复。

### B-S1-2 非回环绑定时自动关闭交互式 API 文档

- **证据等级**：`源码确认`。`create_app()` 用默认 `FastAPI(...)`，未传 `docs_url` / `redoc_url` / `openapi_url`；`localhost` 下 `/docs` 可访问是合理的开发便利。
- **建议**：按 `settings.web_host` 判断，绑定到非回环地址时默认关闭 `/docs`、`/redoc`（`openapi.json` 保留给反代策略决定），并提供显式 `PRIMER_EXPOSE_DOCS` 开关（默认 false）。这是"部署形态自适应"，不是新增认证。配置契约测试需同步。
- **验收**：回环 `docs=200`、非回环 `docs=404`、显式开关可覆盖；不改任何业务端点。
- **回滚单元**：`create_app()` 三个参数 + 一个设置项。

### B-S1-3 收窄 credentialed CORS 的方法/头白名单

- **证据等级**：`源码确认`。`app.py` 的 `CORSMiddleware` 仍是 `allow_methods=["*"]`、`allow_headers=["*"]`，配合 `allow_credentials=True`。Origin 白名单与拒绝 `*` 已修（P1-1/P1-2），这是剩下的一半。
- **建议**：把方法收窄到实际使用的 `GET/POST/PATCH/DELETE/OPTIONS`，头收窄到 `Content-Type`、自定义 `X-Request-ID` 等实际头；以现有前端 `client.js` 与 API 清单为准逐项核对，避免收窄后 SSE/分片上传被拦。
- **验收**：前端关键流程（设计、上传、SSE、导出）在真实浏览器/TestClient 下不回归；413 带 CORS 头不回归；新增负例：`*`/任意 Origin 仍被拒。
- **回滚单元**：`add_middleware` 两个参数。

### B-S2-1 对外部署加固清单（文档，不改产品）

- **证据等级**：`文档确认`。README §部署与安全只有一句"必须加反代 + 限流"，没有可复制的最小配置。
- **建议**：在 `docs/operations/` 增一份「反向代理加固清单」：TLS、`client_max_body_size` 与应用 `PRIMER_MAX_UPLOAD_SIZE` 三层对齐、请求速率/并发限制、`X-Forwarded-Proto` 与 cookie `Secure` 的关系（见 `app.py` 条件 Secure）、`/docs` 关闭、`TMPDIR` 落盘、日志中不落 FASTA 原文与本地绝对路径。附 `nginx` 片段示例（**只作文档示例，不引入仓库部署依赖**）。
- **验收**：文档评审 + 链接登记到 `docs/README.md`；不改运行时。
- **回滚单元**：单篇文档。

### 后端·安全·明确不做

- **产品内加登录/API Key/多租户**：与 SECURITY.md 的 single-user 定位和 K06 冲突，属于产品形态变更，需独立决策，不混进优化方案。
- **请求级速率限制中间件**：目前唯一 429 是任务队列满（已有 `Retry-After`）。README 已把"限流"划给反代；产品内加会与 K01"不加配置/框架"冲突。若将来要加，必须先有并发压测（见 B-P1-1）证明必要。
- **把 job owner cookie 当身份认证**：`job_owner.py` 注释已明确它只是 capability、不是身份。保持文档诚实即可，不升级语义。

---

## 5. 功能优化方案（前 + 后）

### F-P0-1 S1：真实 BLAST 科学真值闭环（PLAN 未实施的最高优先债）

- **证据等级**：`文档确认`。[PLAN §2 S1](../roadmap/2026-10-09-PLAN.md)、[code-audit §1](2026-10-09-code-audit-ci-gates.md)「真实数据缺口」、[remaining-gaps.md](remaining-gaps.md) 均把「固定合成参考 + 真实 BLAST 端到端真值（目标/重复/gap/限制/无索引/截断/差异化报告来源）」列为未验证。当前 CI 的 smoke/消融是 mock 语义门禁，真实 Bowtie B1 只覆盖确定性小样本。
- **问题**：`not_screened` 语义、BLAST 产物配对、截断与"0 命中"的区分，目前只有单测与消融保证"不误升格"，没有真实引擎的正负样本真值表。
- **建议**：按 PLAN S1 建一个**可公开的小型合成 FASTA fixture**（明确 on/off-target、串联重复、indel、3′ mismatch、方向组合、site-limit），跑真实 `blastn`，产出真值 CSV/JSON + 生成方法 + 偏差说明；Python/UI/导出三处核对一致。先写失败用例，再做最小实现。
- **不做**：改 BLAST 评分/阈值（K03）、用 mock 顶替、把"能跑通"写成"灵敏度已验证"。
- **验收**：真实二进制 + 固定参考 FASTA SHA + 确定性真值；截断/无索引/不可用分别标注为 `not_screened` / `unavailable`；加入既有质量门禁（不新增 workflow）；`docs/README.md` 状态从"未验证"改为带证据的记录。
- **回滚单元**：fixture + 真值表 + 定向测试，独立于运行时算法。

### F-P1-1 批量页 `specificity_max_mismatches` 默认与单设计/API 不一致

- **证据等级**：`文档确认`。[PLAN §5.1](../roadmap/2026-10-09-PLAN.md) 明写「默认错配预算：单设计前端由 `0` 对齐到 API 的 `2`（影响已披露）；**批量页仍沿用自身 `0` 默认，属待决项**」。
- **问题**：同一个产品概念在单设计、批量、直接 API 三个入口是两套默认值；`0` 会把搜索退化为精确 k-mer、1–2 错配真实脱靶零召回（S0 记录已披露）。这是**已确认的功能不一致**，不是猜测。
- **建议**：先由所有者决策产品默认值，再一次性对齐三处并写迁移/影响说明。**不得偷偷混进 UI PR**（PLAN §3）。落地时补一张 opt-in/opt-out 表格测试，覆盖批量页提交值、API 接收值与结果语义。
- **回滚单元**：前端初值 + schema 默认值 + 一条测试；决策未定前只登记，不改代码。

### F-P1-2 其余任务入口接入 `Retry-After` 退避

- **证据等级**：`文档确认`。[任务退避](2026-11-02-job-submit-retry-after.md) 明确「其它任务入口退避未接入，不宣称全任务统一」；[docs/README §67/§74](../../docs/README.md) 同样列开放。
- **建议**：把已有的 `useRetryAfter` 复用到剩余异步提交入口（基因组分片 finalize、合成、CDS 提取等），统一"429 时显示倒计时 + 按绝对截止时间阻断提交 + 不自动重放"。复用，不写第二套 hook。
- **验收**：每个入口的即时阻断/到期恢复/编辑输入/非法值用例；不承诺跨页面/跨标签全局限流（现有边界诚实保留）。
- **回滚单元**：各页面几行接入，逐页可撤。

### F-P2-1 PLAN S2：结果复现 JSON（轻量产品打磨）

- **证据等级**：`文档确认`。PLAN §2 S2「用现有页面复用诊断帮助、工具版本、结果复现 JSON（参考 hash、参数、计算证据）、大数据任务状态」，标注尚未实施。
- **建议**：在结果区加一个"复制复现信息"动作，导出参考 FASTA SHA-256、Primer3/BLAST/Bowtie 工具版本、完整参数、证据来源（`whole_genome` / `template_local` / `not_screened`）。**不新增顶级导航**（K09），复用 `ResultsPanel` 现有区域。
- **关键约束**：未筛查/不可用/失败必须原样呈现，不能被复现 JSON 洗成 `pass`（K04）。
- **回滚单元**：一个展示组件 + 一段序列化。

### F-P2-2 实验模块（甲基化）解除 Experimental 的前置条件

- **证据等级**：`文档确认`。[code-audit §1](2026-10-09-code-audit-ci-gates.md)「P2-实验模块」：页面已接线但隐藏为 Experimental，「须有独立实验真值和 UI 测试才解除实验标识」。
- **建议**：先定义该模块的独立金标准与失败样本，再决定是否解除标识；**不要**因为"代码在"就当成熟功能宣传，也不要因为"隐藏"就重写。
- **回滚单元**：`navigation.js` 一个 `hidden` 标志 + 文案。

### F-P3-1 PLAN S3–S7（需逐阶段决策，不在本方案展开施工）

RT-qPCR 转录本/外显子交界（S3）、VCF/SNP read-only 区域筛查（S4）、in-silico PCR 比选（S5）、multiplex/标记扩展（S6）、MIQE 报告/桌面安装（S7）。每条都有独立的金标准与失败样本要求，按依赖顺序**一个阶段一个 PR**（K02）。本方案只登记顺序，不预先承诺范围与时间。

---

## 6. 前端 · 性能 / UI-UX 优化方案

### U-P1-1 键盘焦点两处已复现瑕疵

- **证据等级**：`文档确认`（真实浏览器复现）。[round51](2026-10-18-round51-coldcache-nicgzip-largecds-inp.md) 与 [round52](2026-10-20-round52-accessibility-inp-progress.md)：
  - 「翻页使按钮 disabled 时**焦点掉到 BODY**（可访问性瑕疵，未修）」；
  - 「展开态 searchable combobox Home/End 全无效，而同会话 ArrowDown 生效；非 searchable 展开态生效 3/3」（可用性缺口）；
  - 「120 次 Tab 中前 119 停靠点有 **54 个/45% 是 SVG 特征行**，tab 顺序污染（改进候选，未改产品）」。
- **建议**（三处独立小修，逐个先写失败测试）：
  1. 分页按钮 disabled 前把焦点转移到仍可聚焦的页码/列表容器，避免掉 BODY；
  2. 给 `SearchableSelect` 展开态补 Home/End，与非 searchable 行为对齐；
  3. 给 `GenomeContextPanel` 的 SVG 特征行设 `tabIndex={-1}` / `aria-hidden` 语义（前提是它们不是独立可操作控件，需先确认交互契约），把 Tab 停靠点收敛到真正可操作元素。
- **验收**：真实浏览器 trusted 键盘用例（Enter/ArrowDown/Escape/Home/End/Shift+Tab）、`axe` 扫描、jsdom 回归；不以单次截图为验收。

### U-P1-2 标准 INP 采集（把"代理值"变成"可宣称事实"）

- **证据等级**：`文档确认`。多轮记录反复纠正口径：round49/50 的 `isTrusted=false` 事件不能用；round51/52 明确「4 秒窗口 P98 不是标准 INP」「窗口最大值 P98 不是标准 INP，≥50 窗口不是标准门槛」，标准 collector 采集仍开放。
- **建议**：用 PerformanceObserver（`event` + `durationThreshold: 16` + `isTrusted` 过滤）按 web-vitals 口径采集，固定 CPU 4× + RTT 50 ms + 10 Mbps throttling，记录 ≥50 次真实交互的 98 分位；**报告只写采集到的值，不写"通过/达标"**，并把机器/Chrome 版本/窗口尺寸/样本量一并记录。
- **明确不做**：为拿数字引入 RUM SDK 或第三方服务（K01）。

### U-P2-1 屏幕阅读器 + 跨浏览器矩阵

- **证据等级**：`文档确认`。多轮「未验证」清单持续出现：屏幕阅读器朗读、跨浏览器（Firefox/Safari）、375/768 真实布局、深浅主题对比度、主题切换。
- **建议**：定义一份**最小关键流程矩阵**（设计→结果→导出、上传→索引→模板选择、任务 429→恢复），在 Chromium + Firefox + 一种屏幕阅读器上跑；每格标 `pass / fail / 未验证`，失败单独开缺陷卡，不合并进优化 PR。
- **验收**：矩阵文档 + 真实浏览器记录；不把 jsdom 的 a11y 扫描等价成屏幕阅读器验收。

### U-P2-2 跳页控件（repeat 分页）

- **证据等级**：`文档确认`。round51「无跳页控件（未验证，控件不存在）」、round50/52「repeat 分页」仍开放。最密 50 kb 窗口 305 条、4 页时只能逐页点。
- **建议**：在现有分页组件补"输入页码跳转"，复用已有分页状态；先确认不会与 U-P1-1 的焦点修复冲突。
- **回滚单元**：分页组件一处。

### U-P2-3 375/768 与深浅主题对比度实测

- **证据等级**：`文档确认`。[frontend-audit](frontend-audit-2026-10-05.md) 与 #25 都把「窄屏/主题切换/键盘导航仍未查」「1280 宽右侧空白是布局意图还是浪费未查」列为未验证；#25 只验了 390px 无溢出。
- **建议**：补 375 / 768 / 1280 三档真实布局与对比度测量，先判断右侧空白是设计意图还是浪费，再决定是否改 `.page-shell`；**先量后改**，不凭截图猜。

### U-P3-1 i18n 单文件拆分（候选，需证明收益）

- **证据等级**：`源码确认`。`frontend/src/shared/lib/i18n.jsx` 1336 行，全量打进首屏 bundle。
- **建议**：**先测**它在 gzip 总量与首屏解析里的实际占比；只有占比显著且拆分后不破坏 `t()` 的 `$&` 替换修复（见 AppError 文档）才按命名空间惰性加载。K01 + bundle 15 KiB 增量预算下，默认**不拆**。
- **回滚单元**：按命名空间的几个模块，逐块可撤。

### U-P3-2 巨型组件拆分（候选，需明确场景）

- **证据等级**：`源码确认`。`PrimerDesignPage.jsx` 2161 行、`GenomeContextPanel.jsx` 1799 行、`ResultsPanel.jsx` 1196 行。
- **建议**：**不为行数而拆**。只有当某个具体改动反复因文件过大产生冲突/回归时，才按「一个场景一个 PR」抽出该场景的展示子组件，并先补该场景的失败测试。K02 禁止趁机重写无关模块。
- **明确不做**：引入新状态管理库/表单框架来"解决"文件长度。

### 前端·清理候选

- `@tanstack/react-virtual` 僵尸依赖：[frontend-audit](frontend-audit-2026-10-05.md) 明确「`src/` 零引用、Vite tree-shake、报告不改」。可在**能跑 `pnpm install --frozen-lockfile` 的环境**里单独删并验证 lockfile；不混进功能 PR。
- `docs/architecture/overview.md` 的 React 版本描述：审计时记的是"文档称 19、实际 18"，而 `package.json` 现在是 19.3.1——该漂移已随依赖迁移消失，只需在文档复核时确认，不重复修。

---

## 7. 横切：可观测性、文档、门禁

| 编号 | 项 | 现状证据 | 建议 | 优先级 |
|---|---|---|---|---|
| X-P1-1 | 文档状态口径 | `docs/README.md` 顶部横幅是滚动更新（最新 2026-11-05），`plan.md` 顶部状态段极长、跨 75 轮；历史条目状态易与最新横幅混淆 | 每次改动只更新**受影响那一行**的状态头并带上最新横幅日期，不整篇重写；保持"日期 / 状态 / 基线提交"三要素；读者以 `docs/README.md` 最新横幅 + 代码为准（K08） | P1（文档 hygiene） |
| X-P2-1 | 慢请求阈值可配置 | `logging.py` 硬编码 `elapsed > 1.0` 告警 | 把阈值做成设置项（默认 1.0s），顺带把队列水位（running/queued/in_flight）纳入同一条结构化日志；**不引入 metrics 框架** | P2 |
| X-P2-2 | 并发/容量压测 | capacity §6「未做并发压测（429/413/SSE 慢消费者）与 RSS/耗时测量」 | 与 B-P1-1 合并做一次，产物是带机器/版本/样本量/P50/P95 的实测表；只补证据、不改判定 | P2 |
| X-P2-3 | 门禁不膨胀 | PLAN §4 明确"不开新 CI workflow / runner / 服务" | 上述所有新增测试挂到**既有** `tests/test_ci_gates.py` 或对应模块测试；失败阻断，不加 `continue-on-error` / 无条件 skip | P2（约束） |

---

## 8. 分阶段路线图（对齐 PLAN S0–S8，一个阶段一个 PR）

```text
阶段 0（证据先行，无产品代码）
  B-P1-1 并发基线 + X-P2-2 并发/容量压测 + U-P1-2 标准 INP 采集
  → 产出实测表；任何"优化收益"都要有这张表才允许写进后续 PR
        ↓
阶段 1（小改收口，互不依赖可并行不同 PR）
  B-S1-1 安全响应头 / B-S1-2 非回环关 docs / B-S1-3 收窄 CORS
  F-P1-1 批量页错配默认（需先决策）/ F-P1-2 其余入口退避
  U-P1-1 键盘焦点三处 / U-P2-2 跳页控件
        ↓
阶段 2（PLAN 已列的功能债）
  F-P0-1 S1 真实 BLAST 真值  →  F-P2-1 S2 结果复现 JSON
        ↓
阶段 3（有触发条件才做）
  B-P2-1 gzip 分流 / B-P2-2 目录预构建 / B-P2-3 路径选择 / B-P2-4 RSS
  U-P2-1 屏幕阅读器矩阵 / U-P2-3 布局对比度
        ↓
阶段 4（需所有者逐项决策）
  PLAN S3–S7、k-mer 预筛、实验模块解除标识、对外部署反代清单落地
```

**每个 PR 的 Definition of Done**（沿用 PLAN §5 + AGENTS.md「Verification evidence」）：

- 范围 = 一个用户场景；先有失败用例，再最小变更；
- 报告：文件/符号 touched、精确命令 + exit code、实测结果（或 `未验证`）、回滚单元；
- 门禁：后端全量 pytest + Ruff、前端 lint / Vitest / build / bundle 预算 / `sync-web-assets.mjs` 无漂移、smoke + 科学消融、Docker UI smoke（有环境时）全绿；
- 文档：`docs/README.md` 登记 + `docs/optimization/` 验收记录 + 四个入口文档（README / USER-GUIDE / DEVELOPMENT / WIKI）按需同步；
- 不把静态扫描当运行时结论，不把历史数字当当前门禁。

---

## 9. 每条建议的验收 / 回滚矩阵（速查）

| 编号 | 端·维度 | 主要证据等级 | 关键验收 | 回滚单元 |
|---|---|---|---|---|
| B-P1-1 | 后端·性能 | 文档 + 源码 | 并发上限可断言、429 不丢头、CORS/413 回归 | 一个中间件/端点 |
| B-P2-1/2/3/4 | 后端·性能 | 文档 | 真实对照 P50/P95、0 不一致、语义不变 | 单分支/设置项 |
| B-S1-1/2/3 | 后端·安全 | 源码 | 全响应带头、413/预检不回归、负例仍拒 `*` | 中间件参数 / 设置项 |
| B-S2-1 | 后端·安全 | 文档 | 文档评审 + 链接登记 | 单篇文档 |
| F-P0-1 | 功能·正确性 | 文档 | 真实 BLAST + 固定真值 + 不误升格 | fixture + 测试 |
| F-P1-1/2、F-P2-1/2 | 功能 | 文档 | 三处一致 / 各入口用例 / 复现 JSON 不洗白状态 | 初值 / 接入行 / 组件 |
| U-P1-1/2、U-P2-1/2/3 | 前端·UI/UX | 文档（浏览器） | trusted 键盘、标准 INP 口径、矩阵逐格标注 | 组件级 |
| X-* | 横切 | 文档 | 状态头真实、门禁不膨胀 | 文档/设置项 |

---

## 10. 明确「不建议做」（避免过度设计）

1. 加数据库 / 消息队列 / 微服务 / 第二套 UI / 新 worker 类型（K01）；
2. `uvicorn --workers N` 多进程（capacity §1 会破坏任务查询与去重）；
3. 移除 thermo 全局 `RLock`（capacity §3 明确禁止为提速移除）；
4. 修改 Tm / 3′ / 评分常数 / 默认阈值来"优化"（K03，需独立设计）；
5. 把 mock / 消融 / Bowtie-only 结果写成"全基因组通过"（K04/K11）；
6. 产品内加登录、多用户、API Key 认证或请求级限流框架（与 SECURITY.md 定位冲突）；
7. 为 INP 引入 RUM SDK、为"组件太长"引入新状态库/表单框架；
8. 一次性把 PLAN S3–S7 全做完；
9. 用单次最快运行 / 单次截图 / 静态扫描冒充性能或运行时结论。

---

## 11. 未验证 / 证据边界（本轮诚实声明）

- 本轮**没有运行**后端 pytest / Ruff、前端 lint / Vitest / build、浏览器、Docker、压测或真实 BLAST；所有"现状"来自当前工作树源码与仓库已有验收文档，不代表最新 HEAD 的 CI 结果。
- 本轮**没有测量**任何优化收益，文中不出现加速比/内存下降数字；历史数字仅作"已做过什么"的索引，不作预期。
- 所有标「文档确认·仍开放」的项，状态以 `plan.md` 末尾与 `docs/README.md` 最新横幅为准；若与本文不一致，以代码与最新 CI 为准（K08）。
- 本提案**原始文档不改任何运行时代码**；其中 B-S1-1/2/3 已由后续 [阶段 1 安全硬化 PR](2026-11-04-security-hardening-phase1.md) 按 §8 逐 PR 独立落地并附回滚单元，本条仅描述提案撰写当时的状态。
- F-P1-1（批量页默认值）与 F-P2-2（实验模块）**需所有者决策**后才可施工，本轮只登记。
