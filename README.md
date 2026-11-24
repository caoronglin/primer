# D509 引物设计平台 (D509 Primer Design Platform)

[中文](#中文) · [English](#english)

> 本地优先的引物设计工作台：Python/FastAPI 后端 + React/Vite 前端 + 内置 Primer3 2.6.1。
> 所有计算都在你自己的机器上完成，不联网、不上传序列。
> Local-first primer design workbench: FastAPI + React around a vendored Primer3 2.6.1.
> Everything runs on your machine; no sequence ever leaves it.

> **安全边界 / Security boundary：** v2026.11.24 是**本地单用户**应用，默认只监听 `127.0.0.1`。
> 它没有账号、鉴权和限流；要放到共享网络或公网，必须自己加**带认证的 TLS 反向代理**并限制请求速率与并发。
> v2026.11.24 is a single-user, loopback-only application with no authentication or
> rate limiting. Any shared or public deployment needs an authenticated TLS reverse
> proxy with its own request-size, rate, and concurrency limits. See [SECURITY.md](SECURITY.md).

---

## 文档地图 / Documentation map

| 想做什么 | 看这里 |
|---|---|
| 上手使用（第一次设计怎么做） | [使用手册 docs/USER-GUIDE.md](docs/USER-GUIDE.md) · 应用内「使用帮助」`#/usage` |
| 本地开发、跑测试、提交前门禁 | [开发指南 docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) · [AGENTS.md](AGENTS.md) |
| 查接口、字段、错误码 | [docs/api/openapi.md](docs/api/openapi.md) · [运行时契约](docs/api/runtime-contract.md) |
| 看架构与模块职责 | [docs/architecture/overview.md](docs/architecture/overview.md) · [图解](docs/architecture/visual-guide.md) |
| 运维、容量、打包、发布 | [docs/operations/](docs/operations/) · [容量与运行时](docs/operations/capacity-and-runtime.md) |
| 文档总索引（含优化/验证记录） | [docs/README.md](docs/README.md) |
| Wiki 首页（可直接贴进平台 Wiki） | [WIKI.md](WIKI.md) |

---

## 中文

### 能做什么

| 场景 | 入口 | 说明 |
|---|---|---|
| 单序列引物设计 | 引物设计（单）`#/primer-design` | PCR/qPCR/探针/单侧引物，完整 Primer3 参数（长度、Tm、GC、产物范围、poly-X、3′ 稳定性） |
| 批量引物设计 | 引物设计（多）`#/batch` | CSV/TSV/TXT/XLSX/XLSM 或多模板文本，逐行给出失败原因，可导出 Excel/CSV/JSON |
| 环状模板向外扩增 | 环状扩增 `#/outward` | 在环状模板上删除或线性化一段，用两个向外引物取回整条骨架；坐标为 0-based 半开，跨原点会拆成两段 |
| 模板库与基因组浏览器 | 模板库 `#/genome` | 上传 FASTA（含 `.gz`/`.bgz`）、挂载 GFF3/GTF/BED 注释、按基因或坐标提取区域、提取最长 CDS |
| 特异性检查 | 特异性检查 `#/specificity` | 全基因组 BLAST+ 是**唯一**的特异性判据来源，Bowtie 1 只作辅助命中证据 |
| 质量复核 / 热力学 | 质量复核 `#/quality-review`、热力学检查 `#/thermo` | 发卡、二聚体、异源二聚体、3′ 端稳定性；∆G 是模型估计，不是扩增成功率 |
| 克隆检查（虚拟酶切） | 克隆检查 `#/cloning` | 酶库来自 Biopython，逐个酶给出能力判定，缺乏几何信息时如实报不可用 |
| 合成优化（密码子） | 合成优化 `#/synthesis` | 蛋白反向翻译或 CDS 密码子改写，约束满足情况由**另一套代码独立复核** |
| 参数模板 | 参数模板 `#/presets` | 内置 qPCR/标准 PCR/克隆/测序预设，可增改自己的参数组 |
| 任务历史 | 任务历史 `#/jobs` | 所有长任务（索引、BLAST、批量、CDS、合成）共用一条历史，进程重启后未完成任务标为 `interrupted` |

界面按「设计 / 评估 / 资料」三组组织；`使用帮助`（`#/usage`）与实验性`甲基化引物`（`#/methylation`）不占侧栏行。

### 三分钟跑起来

```bash
# 方式 1：pip（会自动打开浏览器）
pip install -e .
primer                      # http://127.0.0.1:8000

# 方式 2：Docker（数据落在命名卷 primer-data）
docker compose up --build   # http://localhost:8000
```

两个可选依赖组，缺了应用照样能跑，只是对应功能会明确报「不可用」：

```bash
pip install -e ".[cloning]"     # 虚拟酶切需要 Biopython 酶库
pip install -e ".[synthesis]"   # 合成优化需要 dnachisel + numpy + biopython
```

外部比对工具（BLAST+/Bowtie/samtools/SeqKit）放在项目内 `bin/` 树，版本与来源见
[`bin/tools-manifest.json`](bin/tools-manifest.json)；`python scripts/prepare_tools.py` 会下载并校验当前平台
的 BLAST+ 包。没有 BLAST 时不会把「未筛查」写成「通过」。

### 关键语义（先读这几条再解释结果）

1. **特异性检查是显式开关。** `screen_specificity` 默认 `false`，选了一个基因组并不会自动开筛；
   未开筛时结果是 `not_requested`/`not_screened`，**不是通过**。
2. **坐标有三套，别混用。** Primer3 区间是 0-based 半开；GFF/GTF 是 1-based 闭区间；BED 是 0-based 半开。
3. **证据分层。** Primer3 打分只说明「像引物」，BLAST 命中说明「在当前参考下可能结合」，都不等于湿实验成功。
   参考版本、重复序列、旁系同源都会改变结论。
4. **`not_screened` / `unavailable` / 截断 / 失败 永远不会被渲染或记成 `pass`。**

### 配置

优先级：**显式 CLI 参数 > 环境变量 / `.env` > `Settings` 默认值**。完整清单见本文件下方
[配置项 / Configuration](#configuration-配置项)，复制 [`.env.example`](.env.example) 起步。
`tests/test_config_contract.py` 会检查「文档里写的变量都真的有效」以及「所有设置都被文档覆盖」。

Docker 镜像内部固定监听 `:8000`，要换宿主机端口请改 `docker-compose.yml` 的端口映射，而不是 `PRIMER_WEB_PORT`。

### 数据与隐私

上传的序列、索引、注释和任务历史都在 `PRIMER_DATA_DIR`（默认 `./primer-data`）下。
任务历史按 TTL 与条数上限清理（默认 168 小时 / 500 条，设为 `0` 关闭对应限制）。
这些文件可能包含未发表的序列，请按科研数据对待。

---

## English

### What it does

| Workflow | Entry | Notes |
|---|---|---|
| Single-sequence design | Primer Design (Single) `#/primer-design` | PCR/qPCR/probe/single-sided primers with the full Primer3 control set |
| Batch design | Primer Design (Multiple) `#/batch` | CSV/TSV/TXT/XLSX/XLSM or pasted templates, per-row failure reasons, Excel/CSV/JSON export |
| Circular outward amplification | Circular Amplification `#/outward` | Delete or linearize a stretch of a circular template and recover the backbone with outward primers; 0-based half-open coordinates, split across the origin |
| Template library & genome browser | Template Library `#/genome` | FASTA upload (including `.gz`/`.bgz`), GFF3/GTF/BED annotation, region extraction by gene or coordinates, longest-CDS extraction |
| Specificity | Specificity `#/specificity` | Whole-genome BLAST+ is the **only** authority for specificity; Bowtie 1 is supplementary hit evidence |
| Quality review / thermo | Quality Review `#/quality-review`, Thermo Check `#/thermo` | Hairpin, homodimer, heterodimer, 3′-end stability; ∆G is a model estimate, not an amplification probability |
| Cloning check (virtual digest) | Cloning Check `#/cloning` | Biopython enzyme catalogue, per-enzyme capability verdicts, honest "unavailable" instead of an empty digest |
| Synthesis optimisation | Synthesis `#/synthesis` | Back-translate a protein or rewrite CDS codons; constraint satisfaction is re-verified by code that never ran the optimiser |
| Presets | Presets `#/presets` | Built-in qPCR/PCR/cloning/sequencing presets plus your own sets |
| Job history | Job History `#/jobs` | One history for every long job; jobs interrupted by a restart are marked `interrupted` |

### Three-minute start

```bash
pip install -e . && primer            # http://127.0.0.1:8000
# or
docker compose up --build             # http://localhost:8000
```

Optional extras degrade loudly, never silently:

```bash
pip install -e ".[cloning]"     # Biopython enzyme catalogue for virtual digests
pip install -e ".[synthesis]"   # dnachisel + numpy + biopython for codon optimisation
```

External tools live in the project-local `bin/` tree (see
[`bin/tools-manifest.json`](bin/tools-manifest.json)); `python scripts/prepare_tools.py`
fetches and verifies the host-platform BLAST+ archive. Without BLAST nothing is
reported as "passing".

### Rules that keep the results honest

1. **Screening is opt-in.** `screen_specificity` defaults to `false`. Selecting a genome does
   not start a screen, and an unscreened design is `not_requested`/`not_screened` — not a pass.
2. **Three coordinate systems.** Primer3 regions are 0-based half-open, GFF/GTF is 1-based
   closed, BED is 0-based half-open. Convert through named boundary functions only.
3. **Evidence is layered.** A Primer3 score says "plausible primer"; a BLAST hit says "may bind
   this reference"; neither is a wet-lab result. Reference version, repeats, and paralogs change
   the conclusion.
4. **`not_screened`, `unavailable`, truncated, and failed evidence are never rendered or logged
   as `pass`.**

---

## Configuration 配置项

环境变量（`PRIMER_` 前缀）或工作目录下的 `.env`。复制 [`.env.example`](.env.example) 起步。
Configuration comes from `PRIMER_*` environment variables or a `.env` file in the
working directory; the precedence is CLI flag > environment/`.env` > `Settings` default.

| Variable                 | Default            | Description                                |
|--------------------------|--------------------|--------------------------------------------|
| `PRIMER_WEB_HOST`        | `127.0.0.1`        | Bind address                               |
| `PRIMER_LOG_LEVEL`       | `INFO`             | Application log level (`DEBUG`/`INFO`/`WARNING`/`ERROR`/`CRITICAL`) |
| `PRIMER_WEB_PORT`        | `8000`             | Bind port for the CLI/uvicorn entries. The Docker image listens on a fixed internal `8000`; change the host mapping in `docker-compose.yml` instead |
| `PRIMER_EXPOSE_DOCS`     | `false`             | Keep `/docs` / `/redoc` available on a non-loopback bind (loopback keeps them by default). `/openapi.json` stays available either way |
| `PRIMER_DATA_DIR`        | `./primer-data`    | Directory for uploads, jobs, and state     |
| `PRIMER_LOCAL_DATA_ROOT` | (unset)            | Optional separate host directory for reference/template files; blank values use `PRIMER_DATA_DIR/local-data`, not the working directory |
| `PRIMER_MAX_UPLOAD_SIZE` | `8589934592`       | Max storage upload size in bytes (8 GiB)  |
| `PRIMER_MAX_PARSE_SIZE`  | `268435456`        | Max parser input in memory (256 MiB); must not exceed upload size |
| `PRIMER_MAX_EXPANDED_SIZE` | `8589934592`     | Max bytes one compressed upload may decompress to (8 GiB); must not be smaller than the parse limit |
| `PRIMER_MAX_COMPRESSION_RATIO` | `200`         | Max expanded/compressed byte ratio for one compressed upload |
| `PRIMER_CHUNK_SIZE`      | `4194304`          | Chunk size in bytes for chunked uploads (4 MiB) |
| `PRIMER_MAX_WORKERS`     | `4`                | Concurrent persisted-job workers            |
| `PRIMER_JOB_QUEUE_SIZE`  | `32`               | Pending jobs admitted beyond active workers|
| `PRIMER_JOB_IO_WORKERS`  | `2`                | Concurrent genome/upload I/O jobs          |
| `PRIMER_JOB_EXTERNAL_WORKERS` | `2`           | Concurrent Bowtie/BLAST jobs              |
| `PRIMER_JOB_PROGRESS_PERSIST_INTERVAL` | `0.25` | Minimum seconds between progress snapshots |
| `PRIMER_CLEANUP_INTERVAL_SECONDS` | `3600` | Periodic retention sweep interval for abandoned uploads and window caches; `0` disables the periodic sweep (startup still sweeps) |
| `PRIMER_BOWTIE_WINDOW_CACHE_LIMIT` | `64` | Newest cached 10 KB Bowtie window indexes kept per genome; `0` disables pruning |
| `PRIMER_INDEX_CACHE_TTL_SECONDS` | `30` | In-process reuse of a validated FASTA index between coordinate reads (the one-time payload SHA fingerprint is cached separately). `0` disables the index-level cache |
| `PRIMER_FEATURE_CACHE_MAX_MB` | `512` | Resident feature-partition cache budget in MiB for whole-partition reads. Coordinate-window queries use the persisted byte-offset `window_index/` instead and do not need the partition resident; `1024` also keeps large repeat partitions resident for full scans, `0` disables residency |
| `PRIMER_GENE_CDS_MAX_IN_MEMORY_CDS_ROWS` | `500000` | CDS rows one Gene CDS extraction may hold in memory in a single pass. When the annotation store's published CDS row count (partition manifest `type_counts`, otherwise the complete type histogram) exceeds it, extraction re-scans: pass one keeps only gene/transcript rows, pass two collects only this gene's CDS rows, and the assembled FASTA is unchanged. `0` always uses the two-pass (minimum-memory) path; a store without published counts stays on the single pass |
| `PRIMER_JOB_TTL_HOURS` | `168` | Terminal history retention period; `0` disables TTL pruning |
| `PRIMER_UPLOAD_TTL_HOURS` | `72` | Retention period for abandoned upload sessions |
| `PRIMER_JOB_HISTORY_MAX_RECORDS` | `500` | Maximum retained terminal records; `0` disables the cap |
| `PRIMER_JOB_HISTORY_INLINE_RESULT_BYTES` | `65536` | Result size threshold before gzip sidecar archival |
| `PRIMER3_CORE_PATH`      | (auto-detect)      | Path to `primer3_core` binary. `PRIMER_PRIMER3_CORE_PATH` is still accepted as a legacy alias |
| `PRIMER_USE_BINDINGS`    | `true`             | Prefer the Cython bindings; set `false` to force the `primer3_core` subprocess engine |
| `PRIMER_BOWTIE_BIN`      | (auto-detect)      | Optional path to Bowtie 1 executable       |
| `PRIMER_BOWTIE_BUILD`    | (auto-detect)      | Optional path to `bowtie-build` executable |
| `PRIMER_BOWTIE_BUILD_TIMEOUT_SECONDS` | `14400` | Finite seconds allowed for reusable Bowtie index construction; raise for expected large references |
| `PRIMER_BOWTIE_BUILD_THREADS` | `4` | Threads inside one serialized `bowtie-build` process (1–16; capped by host CPU count) |
| `PRIMER_SYNTHESIS_TIMEOUT_SECONDS` | `300` | Deadline for one codon-optimisation run, checked at stage boundaries; a run that passes it reports a timeout instead of returning a partial sequence. `0` disables the deadline |
| `PRIMER_FASTA_INDEXER`   | `auto`             | `samtools` → `seqkit` → Python fallback   |
| `PRIMER_SAMTOOLS_BIN`    | (auto-detect)      | Optional path to bundled/system `samtools` |
| `PRIMER_SEQKIT_BIN`      | (auto-detect)      | Optional path to bundled/system `seqkit`   |
| `PRIMER_BLASTN_BIN`      | (auto-detect)      | Optional path to `blastn` executable. `PRIMER_BLAST_BIN` is still accepted as a legacy alias (the canonical name wins) |
| `PRIMER_MAKEBLASTDB_BIN` | (auto-detect)      | Optional path to `makeblastdb` executable  |
| `PRIMER_OPEN_BROWSER`    | `true`             | Open browser on startup (CLI entry)        |
| `PRIMER_THERMO_CACHE_SIZE` | `10000`          | Thermodynamic calculation cache size. `PRIMER_THERMO_CACHE` is still accepted as a legacy alias |
| `PRIMER_CORS_ORIGINS`    | localhost/127.0.0.1 port 5173 | Comma-separated explicit origins, loaded through Settings from environment or `.env`; environment takes precedence. `*` is rejected; an empty list disables cross-origin access. Port 3080 must now be listed explicitly if needed |

`PRIMER_BOWTIE_BUILD_TIMEOUT_SECONDS` applies only to reusable whole-genome or window index construction, not a completed-index search. Keep it finite and coordinate it with process-manager and job-runner limits. `PRIMER_BOWTIE_BUILD_THREADS` accelerates a single serialized first-time builder; it does not launch competing builders for the same genome and does not change completed-index search options. Its default is 4 (bounded by the host CPU count); set it to `1` when memory headroom is limited. The setting affects a newly built or deliberately rebuilt index only—an already published index is reused immediately and is not rebuilt merely because the thread setting changes. Under the current blocking external-tool implementation, a cancellation request during an active index build is recorded but takes effect after the child process returns.

---

## 开发 / Development setup

环境与门禁的完整说明在 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)，协作约定与「什么算完成」在 [AGENTS.md](AGENTS.md)。

快速版 / quick version：

```bash
# 后端 / backend
uv venv .venv --python 3.14
uv pip install -e ".[dev]" --python .venv/bin/python
make -C primer3/src/libprimer3 clean all
.venv/bin/python -m pytest tests/ -q
.venv/bin/python -m ruff check primer3 tests

# 前端 / frontend（pnpm 是唯一支持的包管理器）
# pnpm 版本由 frontend/package.json 的 `packageManager` 唯一决定；CI/打包脚本经 scripts/pnpm-version.sh 读取，无需逐处改版本号。
cd frontend
pnpm install --frozen-lockfile
pnpm run lint
pnpm run test:run --pool=threads --maxWorkers=1
pnpm run build
cd .. && node scripts/sync-web-assets.mjs
git diff --exit-code -- primer3/web_assets
```

关键约定 / ground rules：

- 只有 **pnpm**（版本由 `frontend/package.json` 的 `packageManager` 固定，锁文件是 `frontend/pnpm-lock.yaml`，仓库里没有 npm 锁文件）。
- Vite 的产物 `frontend/dist/` 由 `scripts/sync-web-assets.mjs` 同步进 `primer3/web_assets/`，Docker、wheel 和便携包都用这一份，**提交前 `git diff --exit-code -- primer3/web_assets` 必须干净**。
- 改 `Settings` 字段必须同时更新 README 的配置表与 `.env.example`，否则 `tests/test_config_contract.py` 会失败。
- 科学判据（Tm 模型、3′ 规则、评分常数、默认值）不随重构/界面/性能改动；先设计、再验证。
- `scripts/release-gate.sh` 会跑完整发布路径（含 wheel/sdist 与资源一致性）。

前端开发时 `pnpm run dev` 在 `127.0.0.1:5173` 起 Vite，`/api/*` 代理到 `:8000` 的后端。

---

## 项目结构 / Project structure

```text
primer3/                     Python 包
├── bindings.py              Cython 绑定包装（calc_tm、design_primers…）
├── core.py                  primer3_core 子进程包装
├── p3helpers.pyx/.c/.so     Cython 辅助扩展（反向互补、序列净化）
├── thermoanalysis.pyx/.c    Cython 热力学扩展
├── web/                     FastAPI 应用
│   ├── app.py               应用工厂
│   ├── settings.py          Pydantic-settings 配置
│   ├── api/v1/              REST 路由（design/genome/specificity/batch/jobs/cloning/synthesis…）
│   ├── services/            业务编排
│   ├── repositories/        持久化
│   ├── schemas/             请求/响应模型
│   ├── genome/              FASTA/GFF/BED/ORF/启动子解析与坐标
│   ├── storage/             内容寻址存储与索引
│   ├── workers/             有界任务调度器
│   └── reference_data/      明确标注的演示参考
├── web_assets/              构建好的前端（由 frontend/dist 同步）
└── src/libprimer3/          Primer3 C 源码与二进制
frontend/                    React + Vite（features/ 按页面划分，shared/ 放总线）
bin/                         第三方工具与发布资产（见 tools-manifest.json）
packaging/                   PyInstaller 打包入口
scripts/                     构建、校验、打包、基准脚本（见 scripts/README.md）
tests/                       Python 测试套件
docs/                        文档（索引见 docs/README.md）
```

---

## 技术栈 / Technology stack

后端：FastAPI、Uvicorn、Pydantic / pydantic-settings、Primer3（C 库 + Cython 绑定）、pandas、openpyxl。
前端：React、Vite、Tailwind CSS、TanStack Query / Virtual、React Hook Form、Zod、Lucide、idb-keyval。
可选：Biopython（`cloning`）、DnaChisel + numpy（`synthesis`）。

---

## API 概览 / API overview

服务运行时（默认回环绑定）：Swagger `http://localhost:8000/docs`、ReDoc `/redoc`、OpenAPI JSON `/openapi.json`。
绑定到非回环地址时，`/docs` / `/redoc` 默认关闭（`/openapi.json` 仍可用），可用 `PRIMER_EXPOSE_DOCS=true` 显式开启。
On a non-loopback bind `/docs` / `/redoc` are disabled by default (the OpenAPI JSON stays available); set `PRIMER_EXPOSE_DOCS=true` to opt back in.
完整清单见 [docs/api/openapi.md](docs/api/openapi.md)，字段契约见 [docs/api/runtime-contract.md](docs/api/runtime-contract.md)。
所有新客户端都走 `/api/v1/*`；`/api/*` 只是过渡兼容层，历史响应形状不保证。

| Method | Path | 用途 |
|---|---|---|
| GET | `/api/v1/health` · `/ready` · `/engine` | 存活、就绪（含引擎与目录）、引擎信息 |
| POST | `/api/v1/design` | 单序列设计（含 `screen_specificity` 显式开关） |
| POST | `/api/v1/thermo` | Tm / 发卡 / 二聚体 |
| POST | `/api/v1/quality/analyze` | 引物对质量复核（含可选 qPCR 证据） |
| POST | `/api/v1/sequence/analyze` · `/reverse-complement` · `/extract` · `/upload` · `/filter` | 序列工具 |
| POST | `/api/v1/genomes` · `/uploads[…/chunks,…,/complete]` · `/uploads/{id}` DELETE | 基因组上传与分片上传 |
| POST | `/api/v1/genomes/from-sequence` | 用粘贴的序列建模板 |
| GET | `/api/v1/genomes` · `/genomes/{id}` · PATCH · DELETE · `/region` · `/features` · `/feature-types` | 模板库、区域与要素窗口 |
| POST | `/api/v1/genomes/{id}/annotations` · `/repeat-annotations` · `/supporting-files` | 挂载注释、重复区域、辅助文件 |
| POST | `/api/v1/genomes/{id}/cds/extract` | 按 `gene_id` 提取最长 CDS（202 + 可取消任务） |
| POST | `/api/v1/promoters/design` | 启动子引物设计 |
| GET | `/api/v1/genome/resources` · POST `/genome/resources/{id}/install` | 内置参考清单与安装 |
| POST | `/api/v1/specificity/local` · `/genome` · `/blast` · `/bowtie`；GET `/blast/status` · `/bowtie/status` | 特异性检查与引擎可用性 |
| POST | `/api/v1/batch/design`；GET `/batch/{id}`；GET `/exports/{id}`；POST `/analysis/export` | 批量设计与导出 |
| GET/POST/PATCH/DELETE | `/api/v1/presets[/{id}]` | 参数模板 |
| GET | `/api/v1/jobs` · `/jobs/queue` · `/jobs/{id}` · `/jobs/{id}/events`（SSE）；POST `/jobs/{id}/cancel` | 任务历史、队列、取消 |
| GET | `/api/v1/cloning/enzymes`；POST `/api/v1/cloning/digest` | 虚拟酶切与克隆检查 |
| POST | `/api/v1/cloning/outward-design` · `/cloning/outward-design/jobs` | 环状模板向外扩增（几何层已验，位置约束不生效，响应里如实标注） |
| POST | `/api/v1/synthesis/optimize` · `/synthesis/jobs/{id}/save-template` | 密码子/合成优化与派生模板 |
| POST | `/api/v1/methylation/design` | 甲基化引物（实验性，侧栏「其他功能」） |
| POST | `/api/v1/local-data/catalog` | 本地目录浏览（模板库导入） |

错误统一为 `status: "error"` + `error.code/message/details/request_id`；队列饱和返回 429 `job_queue_full` 并带 `Retry-After`，
前端 `ApiError.retryAfter` 会把它暴露出来。

---

## Docker 细节 / Docker details

三阶段构建：`node-builder`（Node 26.13.0 + pnpm 12.14.0 构建前端）→ `python-builder`（编译 libprimer3、Cython 扩展并安装依赖）
→ `runtime`（`python:3.14-slim`，只带运行时所需文件，以非 root 用户 `primer` 运行）。
镜像内固定 `:8000`，数据落在命名卷 `/data/primer-data`。

---

## 桌面/便携包 / Desktop & portable builds

用 PyInstaller 打成单文件后端 + 内置前端。完整步骤见 [docs/operations/packaging.md](docs/operations/packaging.md)：

```bash
(cd frontend && pnpm install --frozen-lockfile && pnpm run build)
node scripts/sync-web-assets.mjs
python scripts/prepare_tools.py            # 取并校验宿主平台 BLAST+
make -C primer3/src/libprimer3 clean all
python setup.py build_ext --inplace
pyinstaller packaging/primer-backend.spec --clean --noconfirm
```

产物在 `dist/primer-backend/primer-backend`，发布前先跑 `--help` 冒烟。
`scripts/build-portable.sh`（Linux）、`scripts/build-portable-macos.sh`、`scripts\build-portable-win.bat` 负责平台载体；
CI 分工与产物清单见 [docs/operations/ci-cd.md](docs/operations/ci-cd.md)。官方 BLAST+ 2.17.0+ 归档只有 x86_64，
因此 macOS arm64 不在发布矩阵内。

---

## 部署与安全 / Deployment & security

支持的部署形态是本地单用户：CLI 默认 `127.0.0.1`，Compose 只发布 `127.0.0.1:8000`，应用没有内置鉴权和限流。
要放开绑定地址，前面必须有**带认证的 TLS 反向代理**，并限制请求体大小、速率与并发。
应用自身已补一层基线安全响应头（`nosniff` / `X-Frame-Options: DENY` / `Referrer-Policy`，文档页另有宽松 CSP），并把 credentialed CORS 的方法与请求头收敛到实际使用的白名单；这些**不替代**反代层的认证与限流。

- 安全边界与上报流程：[SECURITY.md](SECURITY.md)
- 发布门禁与运行限制：[docs/operations/release-readiness.md](docs/operations/release-readiness.md)
- 单进程约束、并发上限、磁盘预算：[docs/operations/capacity-and-runtime.md](docs/operations/capacity-and-runtime.md)

---

## 许可 / License

**GPL-2.0**，与 [Primer3](https://github.com/primer3-org/primer3) 一致。全文见
`primer3/src/libprimer3/LICENSE.txt` 与 `gpl-2.0.txt`。

Primer3 is Copyright (C) 1996-2018 Whitehead Institute for Biomedical Research,
Steve Rozen, Andreas Untergasser, and Helen Skaletsky.
The bundled bindings derive from primer3-py 2.3.0 (with the Workbench thread-safety
patch), Copyright (C) 2014-2025 Ben Pruitt & Nick Conway; 2014-2018 Wyss Institute.

## 致谢 / Acknowledgments

- [Primer3](https://primer3.org/) — 引物设计引擎
- [primer3-py](https://github.com/libnano/primer3-py) — Python/Cython 绑定
