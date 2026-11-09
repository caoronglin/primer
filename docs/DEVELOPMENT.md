# 开发指南 / Development Guide

- 日期：2026-11-05
- 状态：**参考**（门禁命令与 CI 保持一致；数字类结论只引用验证记录，不在此处复写）
- 基线：v3.9.3

这是「本地怎么跑起来、改完怎么验」的入口。协作约定与「什么算完成」在
[AGENTS.md](../AGENTS.md)，环境细节与浏览器验证 runbook 在
[operations/development.md](operations/development.md)。

---

## 1. 环境

| 需求 | 版本 | 说明 |
|---|---|---|
| Python | 3.14+ | 3.14 是发布目标；3.15 有独立 CI（见迁移记录） |
| Node.js | `^22.22.2 \|\| ^24.15.0 \|\| >=26.0.0` | `frontend/.nvmrc` 固定 26.13.0 |
| pnpm | `>=12.14.0 <13` | `packageManager` 固定，锁文件 `frontend/pnpm-lock.yaml`；仓库内没有 npm 锁文件 |
| C 编译器 | gcc / clang | 需要编译 Cython 扩展与 libprimer3 |
| Bowtie 1 | 可选 | 只影响错配打分；缺了界面会明确说不可用 |
| BLAST+ | 可选 | 全基因组特异性判据；缺了报不可用 |

```bash
uv venv .venv --python 3.14
uv pip install -e ".[dev]" --python .venv/bin/python
make -C primer3/src/libprimer3 clean all
.venv/bin/python -c "import primer3.p3helpers, primer3.thermoanalysis"
```

前端依赖：`cd frontend && pnpm install --frozen-lockfile`（`node_modules` 是所有前端检查的前提）。

可选依赖组：`.[cloning]`（Biopython 酶库）、`.[synthesis]`（dnachisel + numpy + biopython）。
两者缺失时对应端点报 `available: false`，不会给假结果。

---

## 2. 跑起来

```bash
# 后端（跳过 Cython 扩展前先 make + build_ext）
.venv/bin/python -m primer3.web --reload --no-browser

# 前端 dev server（/api 代理到 :8000）
cd frontend && pnpm run dev

# 长期后台 / 局域网
scripts/serve.sh start|status|logs|restart|stop
```

配置优先级：**显式 CLI 参数 > 环境变量 / `.env` > `Settings` 默认值**。
环境变量名由 `primer3/web/settings.py` 的字段派生（`PRIMER_` + 大写字段名），另有少量文档化别名。

---

## 3. 门禁（与 CI 同一条命令）

```bash
# 后端 / backend
.venv/bin/python -m pytest tests/ -q
.venv/bin/python -m ruff check primer3 tests

# 前端 / frontend
. . scripts/pnpm-env.sh && primer_pnpm_env "$PWD"
cd frontend
pnpm install --frozen-lockfile
pnpm run lint
pnpm run test:run --pool=threads --maxWorkers=1
pnpm run build
cd ..
node scripts/sync-web-assets.mjs
git diff --exit-code -- primer3/web_assets
```

- pnpm 12 的参数转发：`pnpm run test:run -- --pool=threads` 里的 `--` 会把参数变成位置参数被 vitest 忽略，
  必须写成 `pnpm run test:run --pool=threads --maxWorkers=1`。
- `scripts/release-gate.sh` 走完整发布路径（前端构建 + 资源一致性 + 原生构建 + 全量测试 + wheel/sdist 校验）。
- CI 里另有 `tests/test_ci_gates.py`（无下载的 API smoke + 科学消融）与真实 Docker SPA smoke
  （`scripts/ci-docker-smoke.sh`）。**消融 mock 不能替代真实 BLAST/Bowtie 证据。**

---

## 4. 代码地图

后端分层：`api/v1/` 只做 HTTP 与校验 → `services/` 编排放这里 → `genome/` 放序列与坐标算法 →
`repositories/`、`storage/` 负责持久化 → `workers/` 是有界任务调度器。
前端：`features/<页面>/` 一个目录一页，`shared/` 放请求与通用控件，**不要在页面里堆复制的网络请求**。

长任务一律走任务执行器：入队、进度、取消、SSE、重启后标 `interrupted`。
中断/失败/未筛查状态在服务端统一归一，**任何地方都不许把它们写成 `pass`**。

---

## 5. 改动契约（会挂测试的那种）

| 改动 | 必须一起改 |
|---|---|
| `Settings` 字段 | `README.md` 配置表 + `.env.example`（`tests/test_config_contract.py` 双向校验，缺一边就红） |
| API 端点/字段 | `docs/api/openapi.md`；契约变化还要更新 `docs/api/runtime-contract.md` |
| 前端构建产物 | `scripts/sync-web-assets.mjs` 后的 `primer3/web_assets`，且 `git diff --exit-code` 干净 |
| 坐标相关 | 只经命名的边界函数转换，载荷里必须显式标注坐标体系 |
| 科学判据（Tm 模型、3′ 规则、评分常数、默认值） | **不属于重构/UI/性能改动**；需要独立设计与验证，红线见 [优化契约](optimization/pi-agent-optimization-contract.md) §3 |
| 新增优化/验证文档 | 文件头写 `日期 / 状态 / 基线提交`，并在 [docs/README.md](README.md) 登记 |

---

## 6. 写验证记录的规矩

- 写清改了哪些文件/符号、**确切命令与退出码**、测得的结果（没测就写「未验证」）、回滚单元。
- 先让测试失败，再修；「测试全绿」不等于「测到了」——断言要能对错误实现失败。
- 性能结论必须带机器、工具版本、数据指纹、样本量与 P50/P95；不许拿最快一次当结果。
- 文档状态要诚实：已实施就写验证记录并更新状态，别让计划停在「未实施」。

---

## 7. 发布相关

- 版本号在 `pyproject.toml`、`frontend/package.json` 及其 lock、`Dockerfile`、`docker-compose.yml`、
  `primer3/web/_version.py`、`README.md`、`SECURITY.md` 同步，`scripts/check-version-sync.py` 把关。
- 打包：[operations/packaging.md](operations/packaging.md)；发布门禁：[operations/release-readiness.md](operations/release-readiness.md)。
- CI 分工（GitHub Actions + CNB）：[operations/ci-cd.md](operations/ci-cd.md)。

---

## 8. 相关文档

- [operations/development.md](operations/development.md) — 环境细节、SMB 权限坑、agent-browser runbook
- [operations/capacity-and-runtime.md](operations/capacity-and-runtime.md) — 单进程约束、并发上限、磁盘/内存预算
- [api/backend-reference.md](api/backend-reference.md) — AST 生成的后端函数/端点/模型参考（`scripts/docgen_backend_reference.py` 刷新）
- [architecture/overview.md](architecture/overview.md) — 架构总览
- [AGENTS.md](../AGENTS.md) — 协作约定
