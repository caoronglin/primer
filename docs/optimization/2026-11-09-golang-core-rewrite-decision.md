# Issue #35 决策评估：Golang 重构计算核心与多线程核心

> 日期：2026-11-09
> 状态：**决策评估 / 未实施**。本轮只产出书面取舍与证据边界；不改运行时代码、不改科学判据、不改版本号、不触发发布。
> 基线提交：`73b53a5`（`main`，工作树干净；`git status --short` 为空）
> 触发：Issue #35「计算核心模块与多线程核心模块使用 Golang 进行重构，外部使用 Python 作为功能实现层」（Issue 标题为「发布3.9.6 version」）
> 关联：[AGENTS.md](../../AGENTS.md) · [lean PLAN §0](../roadmap/2026-10-09-PLAN.md) · [优化合同 §3](pi-agent-optimization-contract.md) · [容量与运行时](../operations/capacity-and-runtime.md) · [架构总览](../architecture/overview.md) · [全栈优化提案 §10](2026-11-04-full-stack-optimization-plan.md)

---

## 0. 结论先行

- **不把这条指令做成一个运行时重写 PR。** 按 [PLAN §0 K01](../roadmap/2026-10-09-PLAN.md)：「若确实不可替代，须提供故障/性能数据和书面取舍，另开决策 PR」——本 PR 就是那份书面取舍，不是偷懒不干，是先把代价摆上桌。
- 三条硬理由：① 科学判据冻结（AGENTS.md ground rules + K03）；② `JobExecutor` 的单进程语义（[容量与运行时 §1/§3](../operations/capacity-and-runtime.md) + 优化合同 H-P5）；③ 本机无 Go 工具链、CI 无 Go 构建阶段，无法编译、无法验收（K12）。
- **请求的架构其实已部分存在**：Python 是功能层（FastAPI 路由/schemas/services/repositories），计算核心本来就是**编译型原生代码**（vendored Primer3 2.6.1 的 C + Cython 扩展），不是纯 Python。差别只是「C/Cython」而非「Go」。所以「换语言」需要数据证明不可替代，不能凭偏好。
- Issue 标题的「发布3.9.6 version」：本轮无产品代码变更，按 K07/K08 不 bump、不发布；版本保持 `3.9.3`（详见 §8）。

## 1. 先把两个「核心」钉到具体符号

「计算核心」有两种读法，两种都碰到同一批红线，所以都列出。

| 层 | 位置 / 符号 | 规模 | 职责 |
|---|---|---|---|
| 原生科学核心 | `primer3/src/libprimer3/*.c`（`libprimer3.c`、`oligotm.c`、`thal.c`、`dpal.c`…） | vendored Primer3 2.6.1 | Tm / ΔG / 发夹 / 二聚体 / 3′ 稳定性 / 引物对评分 |
| Cython 绑定 | `primer3/thermoanalysis.pyx`、`primer3/p3helpers.pyx` + 生成的 `.c` | 2479 / 449 行 | CPython C API 扩展，由 `setup.py` 的 `ext_modules` 编译 |
| primer3-py 包装 | `primer3/bindings.py`(617)、`analysis.py`(2007)、`core.py`(101)、`argdefaults.py` | 合计 3101 行 | 进程级 thermo 锁、参数默认值、Boulder 接口 |
| 适配器 | `primer3/web/primer3_adapter/__init__.py`：`Primer3Runner` / `BindingsRunner` / `SubprocessRunner`、`_THERMO_NATIVE_LOCK` | — | in-process 绑定 vs 子进程降级；thermo 全局 `RLock` |
| Python 运算逻辑 | `services/design_service.py`(2132)、`thermo_service.py`(668)、`quality_service.py`(587)、`batch_service.py`(489)、`sequence_service.py`、`genome/*` | services 合计 12586 行（另计 `genome/*`） | 候选池/排序/质控/特异性合并/坐标解析——**与科学常量纠缠** |
| 多线程核心 | `primer3/web/workers/executor.py`：`CancellationToken`(111)、`ProgressReporter`(129)、`Job`(199)、`BoundedThreadPoolExecutor`(433)、`JobExecutor`(489)、`get_executor`(1469)、`get_io_executor`(1478) | 1499 行 | 有界准入(429 + `Retry-After`)、优先级老化、cpu/io/external 车道、owner 去重、协作取消、SSE 进度、持久化历史（`_HISTORY_FORMAT_VERSION = 2`、gzip sidecar）、重启→`interrupted`、genome reader 删除互斥 |
| Python 功能层 | `api/v1/`、`schemas/`、`services/`、`repositories/`、`storage/`、`genome/`、React SPA | — | 请求校验、业务编排、BLAST/Bowtie 子进程封装、持久化、UI |

关键事实：同步端点走 anyio 线程池（默认 40），与持久化任务池**分离**；`design_primers` 不在 thermo 全局锁内，但所有发夹/二聚体/Tm 调用持有该进程级 `RLock`（[容量与运行时 §3](../operations/capacity-and-runtime.md)）。换句话说，**多线程核心不是为了把 thermo 并行化，而是为了有界地排队长任务**。

## 2. 逐条核对硬约束

| 约束 | 出处 | 与本次指令的冲突 |
|---|---|---|
| 简约是验收项；不加新 worker 类型 / 第二套任务引擎 | AGENTS.md ground rules；[PLAN K01](../roadmap/2026-10-09-PLAN.md)；[提案 §10(1)](2026-11-04-full-stack-optimization-plan.md) | Go 调度器 = 第二套任务引擎；唯一豁免路径是「故障/性能数据 + 书面取舍 + 独立决策 PR」 |
| 复用执行器；不新增平行调度系统 | [优化合同 §2、H-P5](pi-agent-optimization-contract.md) | 新 goroutine 池与现有 `JobExecutor` 平行，去重/取消/SSE/历史要重做 |
| 不得在重构中改科学判据（Tm 模型、3′ 规则、评分常数、默认值） | AGENTS.md ground rules；[PLAN K03](../roadmap/2026-10-09-PLAN.md) | 用 Go 重写科学核心=重实现 `DEFAULT_GLOBAL_ARGS`、`THERMO_THRESHOLDS`、`SPECIFICITY_PREFILTER_MIN_PRIMER3_SCORE` 等常量背后的语义，必须独立设计 + 真实参考验证 |
| 单进程内存状态，禁 `uvicorn --workers N`；thermo 全局锁不可为提速移除 | [容量与运行时 §1/§3](../operations/capacity-and-runtime.md) | 跨语言边界必然引入 IPC/子进程，任务查询、去重、`interrupted` 恢复、SSE 全部失效；换语言也**不解除** thermo 的串行 |
| 长计算复用 `JobExecutor`、进度与 SSE；取消与清理 | [优化合同 H-P5](pi-agent-optimization-contract.md) | 新边界要重验取消/超时/失败/截断不得显示为 `pass`（AGENTS.md：不把 `not_screened`/`unavailable` 写成通过） |
| 坐标与证据语义 | [优化合同 H-A](pi-agent-optimization-contract.md) | 0-based 半开 / GFF 1-based 闭 / BED 转换要在新边界两端各自重验 |
| 一个阶段一个 PR，不趁机重写无关模块 | [PLAN K02](../roadmap/2026-10-09-PLAN.md) | 这不是一个可逆小切片 |
| 发布权威 / 状态真实 | [PLAN K07/K08](../roadmap/2026-10-09-PLAN.md) | 见 §8 |
| 环境缺失标「未验证」，不跳过失败门禁 | [PLAN K12](../roadmap/2026-10-09-PLAN.md) | 见 §4 |

仓库历史还给了直接先例：`CHANGELOG.md` 记录曾存在「可选的 Rust 加速层」，因 `primer3/_rust.py` 从未被业务代码导入、加速实际未生效、且 Tauri 没有 CI 构建任务，已连同 `crates/`、`src-tauri/`、`Cargo.toml` 与守护脚本一并删除。引入第二套编译型运行时的失败模式在这里发生过一次。

## 3. 如果真要做，工程影响面

- **边界**：新增 Go module + cgo / gRPC / 共享内存 / 子进程 IPC；Python 侧所有服务调用要改成跨进程，异常、取消、进度回调、结果序列化都要重新定义契约。
- **构建链**：`Dockerfile` 新增 Go builder stage 与产物；`.cnb.yml`、GitHub `quality-baseline` / `docker` / `build-desktop` workflows、`setup.py`/`pyproject.toml` 的 package-data、`packaging/primer-backend.spec`（PyInstaller）、wheel/sdist 全部要改；`make -C primer3/src/libprimer3 clean all` 与 `setup.py build_ext --inplace` 的现有原生构建要保留还是替换需定案。
- **三平台交付**：Linux/Windows/macOS 便携包都要有 Go 交叉编译产物与校验；当前 Windows 便携包本就因 runner 额度外部阻塞（见 `docs/optimization/2026-10-29-portable-release.md`），新增一层只会放大阻塞面。
- **测试**：现有后端用例（历史验收记录口径约 2000+，**非本轮实测**）、CI smoke / 科学消融 / 真实 Bowtie B1 / Docker UI smoke 都要在新边界重验；`tests/test_ci_gates.py` 的消融明确要求 BLAST 缺失/失败不得升级为 `pass`。
- **科学验证前置债**：[PLAN S1「真实 BLAST 真值」仍是 P0 未实施](../roadmap/2026-10-09-PLAN.md)。重写计算核心前必须先有独立金标准 + 逐键对拍。粒度参考历史：primer3-py 2.3.0→2.3.1 升级做过 A/B 对拍，4 处差异且设计/热力学输出逐键相同才敢合。
- **迁移/回滚**：无法用单 PR 回滚到等价语义，需要并行双跑 + 逐键 diff + 开关，本身就是一个多阶段项目。

## 4. 本机环境与证据边界（诚实声明）

| 项 | 实测 |
|---|---|
| `go version` | **无 Go 工具链** |
| `gcc` / `make` | **均不存在** |
| 系统 Python | 3.11.2（项目 `requires-python >=3.14`） |
| `.venv` / `frontend/node_modules` | **均不存在** |
| CI 镜像 | `python:3.14-slim` / `node:26.13.0-alpine`；`.cnb.yml` 与两个 GitHub workflow **无 Go 构建阶段** |
| Dockerfile 原生构建 | gcc + g++ + make + `setup.py build_ext`，产物为 Cython `.so` 与 libprimer3 二进制 |

因此本轮**无法编译/运行任何 Go 代码，也无法跑后端/前端全量门禁**；按 K12 全部标「未验证」，不声称任何运行时行为或性能收益。文中**不含任何加速比 / 内存数字**。本轮可跑且已跑的只有 §7 那几条纯 stdlib 检查。

## 5. 选项矩阵（留给所有者决策）

| 选项 | 做什么 | 前置证据 | 硬约束 | 回滚 |
|---|---|---|---|---|
| **A 维持现状（推荐）** | Python 功能层 + 现有 C/Cython 原生核心 + 单进程 `JobExecutor`；继续按 PLAN S0–S8 推进 | 无 | 完全兼容 | 无需改动 |
| **B 有界切片（条件触发）** | 若出现**实测**瓶颈，挑一个纯函数（如 `sequence_service` 的 GC/ORF/motif 或某段解析）在现有适配器/服务边界后替换；先写失败测试，再做真实 A/B + 科学消融 | 机器/工具版本、数据集指纹、样本量、P50/P95；不得用单次最快运行 | 不动 Tm/ΔG/3′/评分常数、不动 `JobExecutor`、不新增调度系统、不改 API 字段 | 单提交 |
| **C 完整 Go 重写（需新项目）** | 另起引擎项目：先补 S1 真值、定 IPC 契约、重建 CI 与三平台打包，再逐阶段迁移 | 独立设计 + 真值验证 + 并行双跑对拍 | 属于另开项目/仓库，不是本仓库的小 PR | 多阶段项目级 |

## 6. 如果选 B，下一步可直接交付什么

1. 先取数据复现瓶颈：机器、工具版本、数据集 SHA-256、样本量、P50/P95、worker 配额。
2. 一个 TDD 先红后绿的薄切片：不改任何科学常量、不动 `JobExecutor`、不动 API 载荷；输出逐键对拍。
3. 给出回滚单元（单提交）与「未验证」清单。

如果所有者确认要 C，请把它当作新项目的立项决策，本仓库继续保持 A 或 B 的节奏，避免让发布线停在一个无法验收的重写上。

## 7. 本轮验证证据与回滚单元

**改动文件/符号**：新增本文档；`docs/README.md` 顶部登记一条横幅。无运行时代码、无科学判据、无版本号、无配置契约改动。

| 命令 | exit code | 结果 |
|---|---|---|
| `git status --short`（改前） | 0 | 空，工作树干净 |
| `python3 scripts/check-version-sync.py` | 0 | 5 个机器可读版本源均为 `3.9.3`，README/SECURITY 版本表述无漂移；`Version sources are in sync.` |
| `python3 scripts/check-docs-links.py` | 0 | `Documentation links OK (12 entry documents).` |
| `git diff --check` | 0 | 无空白错误 |

**未验证**：后端 pytest 全量 / Ruff、前端 lint / Vitest / build / 预算 / 资源对账、真实 Bowtie B1、Docker UI smoke、跨平台打包、任何 Go 编译与运行、任何性能测量。本机不具备条件（§4），交由平台 CI 事件与具备工具链的环境验证；不作为通过结论。

**回滚单元**：单 PR / 单提交 revert 即可。纯文档，无数据格式迁移、无持久化变化、无科学默认值改动，旧客户端不受影响。

## 8. 关于 Issue 标题「发布3.9.6 version」

- 版本真源由 `pyproject.toml` 统辖：`scripts/check-version-sync.py` 强制 5 个机器可读源（`pyproject.toml`、`frontend/package.json`、`primer3/web/_version.py`、`Dockerfile`、`docker-compose.yml`）一致，并检查 `README.md`/`SECURITY.md` 的版本表述；`.github/release-intent.json` 另有 `scripts/release-intent.py` 与 `tests/test_release_intent.py` 的断言。当前全部为 `3.9.3`。
- 本轮无产品代码变更，**没有可发布的内容**；按 [K07](../roadmap/2026-10-09-PLAN.md)「只有最新 HEAD 的必需 CI 和对应平台原生包/校验都成功、GitHub Release 已公开且六文件齐全才写已发布」，改版本号文件不构成发布，反而会让门禁变红、状态失真。
- 另：Issue #33 的 PR #34 仍 open 且有行级评审待修，与本决策无关，本轮未触碰。
- 若所有者要发 3.9.6，那是 `scripts/release-gate.sh` + `tag_push` 的独立发布动作，需要先有合并进 `main` 的产品改动与全绿门禁；与本决策 PR 分开验收。
