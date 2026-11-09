# 阶段 1 安全硬化：基线响应头 / 非回环关文档 / 收窄 credentialed CORS

> 日期：2026-11-04
> 状态：**已实现并有定向测试 + 全量门禁 + 真实 HTTP 证据**；本轮只动边界内可加固项，不引入登录/限流框架、不碰科学判据
> 基线提交：`9192461`（`main`，工作树干净；方案见 [全栈优化提案 §4](2026-11-04-full-stack-optimization-plan.md)）
> 触发：Issue #30「开始执行吧」——按提案 §8 阶段 1 的一个可逆切片落地 B-S1-1 / B-S1-2 / B-S1-3
> 证据口径：命令 + exit code + 实测条数；收益数字（加速比/内存）本轮**不写**，因为本轮是边界加固不是性能优化

## 1. 范围（做了什么 / 没做什么）

本轮把提案 §4 里三条「源码确认、小改动可收口」的 P1 安全项一次性落地，作为一个 PR：

| 编号 | 项 | 改动 |
|---|---|---|
| B-S1-1 | 基线安全响应头 | 新增纯 ASGI `SecurityHeadersMiddleware`，对**每个** HTTP 响应补 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer`；`/docs`、`/redoc` 另加一条宽松 CSP 基线 |
| B-S1-2 | 非回环关文档 | `create_app()` 按 `settings.web_host` 判定：非回环绑定时默认关闭 `/docs` / `/redoc`（`/openapi.json` 保留），新增 `PRIMER_EXPOSE_DOCS` 显式开关（默认 false） |
| B-S1-3 | 收窄 credentialed CORS | `allow_methods` / `allow_headers` 从 `["*"]` 改为按真实客户端（`client.js` + 分片上传 hook）核对的显式白名单 |

**明确没做**（守住 SECURITY.md 的 single-user 定位与 K01/K06）：产品内加登录 / 多用户 / API Key 认证、请求级限流框架、把 job owner cookie 升级成身份认证、把 CSP 做成带 nonce 的构建体系、改任何 Tm/3′/评分常数/默认阈值、动上传/索引/gzip/队列等已闭环路径。

## 2. 实现要点（为什么这么写）

- **纯 ASGI 而非 `BaseHTTPMiddleware`**：413 拒绝、`CORS` 预检、SSE 流式响应都不走 Starlette `Response` 对象。中间件在 `http.response.start` 注入头，才能覆盖这些响应。新增一条针对流式响应 `response.start` 的结构性测试（多 body chunk）。
- **注册顺序**：`SecurityHeadersMiddleware` 最后注册 → 成为**最外层**。`CORSMiddleware` 会短路预检请求、根本不调用内层 app，所以任何放在 CORS 内层的中间件都装饰不到预检响应。同时 CORS 仍包住 `RequestBodyLimitMiddleware`，历史 P2-1「413 必须带 CORS 头」不变；最外层只**加**头、不改写响应，因此不破坏该修复。
- **回环判定针对绑定地址**：`_is_loopback_host()` 用 `ipaddress` 分类；`0.0.0.0` / `::` 监听全部网卡，属**非回环**（Dockerfile CMD 固定 `--host 0.0.0.0`，文档默认关闭）；未知主机名一律当作非回环，避免拼写导致意外暴露。
- **CLI 与 factory 共用同一绑定地址**：`uvicorn --factory` 启动的 `create_app()` 读不到 `--host` 参数，所以 `main()` 在调 `uvicorn.run` 前把已解析的 `args.host` 发布到 `PRIMER_WEB_HOST`（显式 flag 优先的契约不变）。否则 `primer --host 0.0.0.0` 会仍按回环默认值把 `/docs` 开着。
- **显式 404 路由**：`docs_url=None` 时 `/docs` 会被 SPA catch-all 接成 `index.html`（200）。补两个 `include_in_schema=False` 的 404 路由，让「关闭」是事实而非错觉。
- **CORS 白名单**：方法 = 客户端实际会发的 `GET/POST/PUT/PATCH/DELETE/OPTIONS/HEAD`（收紧掉 `QUERY` 及任意方法）；头 = `Content-Type`、`X-Request-ID`、`X-Chunk-SHA256`（starlette 自动并入 safelisted `Accept`/`Accept-Language`/`Content-Language`）。任意未列出的头/方法预检返回 400，任意 Origin 仍被拒。
- **CSP 是宽松起点**：Swagger UI / ReDoc 从 CDN 取脚本样式，`script-src`/`style-src` 保留 `'self' 'unsafe-inline' https://cdn.jsdelivr.net`，`frame-ancestors 'none'`、`base-uri 'self'`；不引入 nonce 构建（§10「不建议做」）。

## 3. 文件 / 符号 touched

- `primer3/web/app.py`：新增 `SecurityHeadersMiddleware` + `_DOCS_CSP`；`create_app()` 加 `docs_url`/`redoc_url` 判定、文档关闭时两条 404 路由、`add_middleware(SecurityHeadersMiddleware)`、CORS 两个参数收窄；同步修正两处过时的「CORS outermost」注释。
- `primer3/web/app.py`（同上）：`_is_loopback_host()` 分类绑定地址。
- `primer3/web/__init__.py`：`main()` 在启动前把解析后的 `--host` 发布到 `PRIMER_WEB_HOST`，让 factory 与 uvicorn 看到同一地址。
- `primer3/web/settings.py`：新增 `expose_docs: bool = False`。
- `README.md`：配置表加 `PRIMER_EXPOSE_DOCS`；API 概览与「部署与安全」补文档关闭条件与响应头/CORS 说明。
- `.env.example`：加 `PRIMER_EXPOSE_DOCS=false` 注释块。
- `tests/test_security_hardening.py`（新增，21 用例）：基线头（200/404/413/预检/文档页）、非回环关文档 + 显式开关 + 业务端点不受影响、CORS 正例/负例、流式响应 `response.start`、设置项契约。
- `docs/README.md`：登记本记录。

## 4. 验证证据（精确命令 + exit code + 结果）

全部在本机 Python 3.14.10 / Node 26.13.0 / pnpm 12.14.0 / Bowtie 1.3.1 实跑。

```text
先写失败用例（TDD 红态）：
  .venv/bin/python -m pytest tests/test_security_hardening.py -q
  -> 13 failed, 7 passed（失败点：三个基线头缺失、/docs 在非回环仍 200、未列出头被放行、expose_docs 字段不存在）
  （补回环分类 / CLI 发布 / 流式覆盖后扩展到 29 用例）
改完后：
  .venv/bin/python -m pytest tests/test_security_hardening.py -q
  -> 29 passed, exit 0

后端全量（含真实 Bowtie B1 引擎门禁）：
  env PRIMER_BOWTIE_BIN=/usr/bin/bowtie PRIMER_BOWTIE_BUILD=/usr/bin/bowtie-build \
      PRIMER_REQUIRE_B1_ENGINE=1 PRIMER_DG_CRITERION=1 \
      .venv/bin/python -m pytest tests/ -q
  -> 2020 passed, 9 skipped, exit 0（205.64 s）
  B1 单独：tests/benchmark/test_b1_offtarget.py -q -o addopts='' -> 4 passed, exit 0
  科学消融/证据：test_gapped_evidence + test_blast_service + test_bowtie_service -> 32 passed, exit 0
  定向回归合集（cors/request-bounds/api-v2/config-contract/docs-links/app-errors/sse/upload/e2e/version）-> 263 passed, exit 0

  .venv/bin/python -m ruff check primer3 tests            -> All checks passed!, exit 0
  .venv/bin/python scripts/check-version-sync.py          -> exit 0
  .venv/bin/python scripts/check-docs-links.py            -> 12 entry documents OK, exit 0
  .venv/bin/python scripts/sanity.py                      -> 2 pairs / ALL SYSTEMS OPERATIONAL, exit 0

前端全量（本轮未改前端源码，按 AGENTS.md 仍跑全门禁）：
  pnpm install --frozen-lockfile                          -> Done, exit 0
  pnpm run lint                                          -> exit 0
  pnpm run test:run --pool=threads --maxWorkers=1        -> 93 files / 692 passed, exit 0
  pnpm run build                                         -> built in 413 ms, exit 0
  node scripts/check-frontend-budget.mjs                 -> +5332 B（上限 15360 B）, exit 0
  node scripts/sync-web-assets.mjs                       -> 41 assets synced, exit 0
  git diff --exit-code -- primer3/web_assets             -> exit 0（无漂移）
```

**真实 HTTP**（独立 uvicorn 进程 `0.0.0.0:8877`，`PRIMER_MAX_UPLOAD_SIZE=2048`，httpx `trust_env=False`）：

```text
GET  /api/v1/health          200  三个基线头齐
GET  /api/v1/nope + Origin   404  三个基线头 + CORS 反射 + credentials 齐
OPTIONS 预检                 200  三个基线头 + allow-methods 仅白名单 + 自定义头被允许
OPTIONS Origin=evil.example  400  allow-origin 不反射
OPTIONS method=TRACE / header=x-evil  400（方法/头未列出被拒）
POST 413 oversized           413  三个基线头 + CORS + X-Request-ID 齐（P2-1 未破）
GET  /docs / /redoc          404  CSP 基线在；/openapi.json 200
GET  /index.html             200  三个基线头 + no-cache 齐
SSE 流式路径                      response.start 带三个基线头（另有结构化单测）
回环绑定 127.0.0.1:8878     /docs 200 · /redoc 200 · /openapi.json 200
CLI --host 0.0.0.0          已发布到 PRIMER_WEB_HOST，factory 判定文档关闭（结构测试）
```

## 5. 回滚单元

- `SecurityHeadersMiddleware`：删掉 `app.add_middleware(SecurityHeadersMiddleware)` 一处即恢复；无状态、无新依赖。
- `docs_url`/`redoc_url` + 两条 404 路由 + `expose_docs` 设置项：`create_app()` 三个参数、`settings.py` 一个字段、README/`.env.example` 两行，整体可一次 revert。
- CORS 两个参数：`add_middleware` 两行改回 `["*"]` 即可。
- 新增测试与本文档随 PR 一起撤，不影响运行时。

## 6. 未验证 / 边界

- 真实浏览器下的 CSP 兼容性（Swagger/ReDoc 依赖 CDN）与跨浏览器点击劫持行为**未验证**；CSP 是宽松起点，不宣称「已通过 CSP 审计」。
- Starlette 内置的 `ServerErrorMiddleware` 位于用户中间件栈之外；若出现未捕获异常由它直接生成裸 500 响应，该响应不带本轮新增的头。**本轮不为此加自定义异常处理**（避免为边缘路径增复杂度），如实标注；业务错误（413/404/429/422 等）走 `register_error_handlers`，均在覆盖范围内。
- Docker UI smoke 本轮**未跑**（环境无 docker 守护进程）；Compose 仍是 loopback-only，Dockerfile CMD 固定 `0.0.0.0`，按新规则文档页在容器内默认关闭——这是预期行为，但只由 TestClient / 真实 uvicorn 验证，未由容器验证。
- 反代加固清单（B-S2-1）、并发压测（B-P1-1）、真实 BLAST 真值（F-P0-1）等仍在提案后续阶段，未在本次范围。
- 批量页错配默认（F-P1-1）、实验模块解除标识（F-P2-2）仍需所有者决策，未动。
