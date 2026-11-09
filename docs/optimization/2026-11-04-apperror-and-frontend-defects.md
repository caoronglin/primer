# 审查：AppError 构造、本地目录 422、导出下载与 i18n 替换（2026-11-04）

> 日期：2026-11-04
> 状态：**已实现并有定向测试**；端到端 HTTP 与浏览器验证依赖 CI（见 §4）
> 基线提交：`e46dd0e`（工作树干净）
> 触发：Issue #22「审查优化前端和功能后端问题」

## 1. 范围

按 `AGENTS.md` 的口径做「事实性错误」审查，只收口能被源码、定向测试或命令输出证明的缺陷；
性能收益、跨浏览器与屏幕阅读器结论本轮一律不写。科学判据（Tm/3′/评分常数）未触碰。

## 2. 修复项

### F1 所有 `AppError` 子类实例化即抛 `TypeError`（后端，唯一 500 面）

- **位置**：`primer3/web/errors.py:12-29`。
- **根因**：`Exception.__init__` 只接受位置参数，原实现
  `super().__init__(message, status_code=status_code)` 会先于属性赋值抛
  `TypeError: AppError() takes no keyword arguments`。
- **影响**：`register_error_handlers` 的 `@app.exception_handler(AppError)` 永远接不到这些异常；
  任何一次参数校验失败、404、413、409、429、504 都会落到 `Exception` 兜底分支，
  变成 `500 internal_error`（`Retry-After` 头、`error_code`、`details` 全部丢失）。
- **证据等级**：已复现（旧实现的等价类）：

```text
class AppError(Exception):
    def __init__(self, message, *, status_code=400):
        self.message = message; super().__init__(message, status_code=status_code)
AppError("boom")  -> TypeError: AppError() takes no keyword arguments
```

- **修复**：`super().__init__(message)` 后赋值字段（与 Python 异常语义一致）。
- **验收**：`tests/test_app_errors.py`（新增）覆盖基类与 7 个子类的 status/error_code/headers。

### F2 本地目录扫描：显式 `null` 目录返回 422（前后端契约不一致）

- **前端**：`frontend/src/features/genome/LocalDataCatalogPanel.jsx` 发送
  `{ directory: directory.trim() || null }`；`frontend/src/shared/api/hooks.js:117-124`
  原本还有一层 `directory || null`。
- **后端**：`LocalDataCatalogRequest.directory: str | None`（`primer3/web/schemas/local_data.py`），
  pydantic 对 `str | None` 字段收到显式 `null` 会报 `string_type` → 422。
- **影响**：面板默认「路径为空即扫描配置根」的**正常路径**返回 422，用户看到的是一条校验错误而不是目录列表。
- **修复**：前端空输入发送 `""`；后端 `field_validator(mode="before")` 把 `None`/空串/纯空白统一为
  `None`（即 `PRIMER_LOCAL_DATA_ROOT`）。旧版客户端发 `null` 也不再 422。
- **验收**：`frontend/src/features/genome/LocalDataCatalogPanel.test.jsx`（新增 1 例，先失败后通过）；
  `tests/test_local_data_service.py::test_catalog_request_treats_null_and_blank_directory_as_unset`。

### F3 导出下载：anchor 未挂载 + 忽略注入的 sidecar base（前端）

- **位置**：`features/thermo/ThermoPage.jsx`、`features/results/QualityReviewPage.jsx`（anchor 未 `appendChild`）；
  `shared/api/hooks.js:getExportUrl`（只读 `VITE_API_URL`）。
- **影响**：Firefox/Safari 对未挂载 anchor 的 `click()` 不触发下载 → 导出按钮静默无反应；
  启动器注入 `window.__PRIMER_API_BASE__` 时，`<a download>` 指向 SPA 源而不是 sidecar，
  下载 404（该值只在运行时注入，构建期 `VITE_API_URL` 为空）。
- **修复**：挂载 → click → 卸载 → revoke；`getExportUrl` 与 `apiClient` 使用同一解析顺序并去掉尾部 `/`。
- **验收**：`frontendEvidence.review.test.jsx` 的 R5-9/R5-10 由「KNOWN DEFECT」反转为断言正确行为；
  `QualityReviewPage.review.test.jsx`（V3-10）同理；`shared/api/hooks.test.jsx` 新增 2 例。均先失败后通过。

### F4 `t()` 用字符串替换，`$&`/``$` ``/`$'` 破坏消息（前端）

- **位置**：`shared/lib/i18n.jsx`（`text.replace(new RegExp(...), String(v))`）。
- **影响**：文件名或模板名含 `$&` 时渲染出 `{name}` 字面量；含 ``$` `` 时把占位符前缀重复一遍
  （实测 `Selected x$`y (1 KB)` → `Selected xSelected y (1 KB)`）。
- **修复**：替换值改为函数形式 `() => String(v)`，不再解释替换模式。
- **验收**：`shared/lib/i18n.test.jsx`（新增 2 例，先失败后通过）；R5-6 反转为正确断言。

### 文档一致性

`shared/api/hooks.js` 的 R5-9、`ThermoPage` 的 R5-10、`i18n` 的 R5-6 原本以「KNOWN DEFECT」形式
**断言错误行为**，与 `AGENTS.md`「不得把缺陷写成预期」冲突；本轮这四个 describe 已改写为断言正确行为，
标题去掉 `KNOWN DEFECT` 前缀。

## 3. 未改动的部分（本轮结论：不是缺陷或需所有者决策）

| 项 | 结论 |
|---|---|
| `features/primer-design/SequencePrepPage.jsx` | 无路由、无 import，仅被 review 测试引用；legacy `/api/analyze` 端点仍在 `app.py:282` 且仍被 `tests/test_api_v2.py`、`tests/full_e2e_http.py` 覆盖（文档 `docs/api/openapi.md:175` 登记为兼容入口）。删除页面属于产品决策，本轮不动 |
| `apiClient.timeout(ms)` | 仓库内无调用点；改为「不泄漏定时器」属推测性重构，按简约原则不动 |
| CORS / 上传上限 / 清理任务 | 前两轮已有结论（`plan.md` §3），本轮未复验，不重复声明 |

## 4. 验证与证据边界

本机只有 Python 3.11，无法导入使用 PEP 695（`class DataResponse[T]`）的 `primer3/web`，
后端全量与 HTTP 证据由 CI（`quality-gate`，Python 3.14）给出；本轮后端修复的定向验证方式：

```text
python3 -m ruff check primer3 tests                        -> All checks passed (exit 0)
primer3/web/errors.py 单独 exec + 断言 status/error_code/headers -> 16 项 0 不匹配
primer3/web/schemas/local_data.py 单独导入 + 4 组输入断言      -> 通过
```

前端（本机实跑）：

```text
cd frontend && pnpm run lint                               -> exit 0
pnpm run test:run --pool=threads --maxWorkers=1            -> 90 files / 672 tests passed (exit 0)
pnpm run build                                             -> exit 0
node scripts/check-frontend-budget.mjs --report            -> increment +3042 B (limit 15360 B)
node scripts/sync-web-assets.mjs                           -> 40 assets 同步（web_assets 随构建哈希更新）
```

先失败后通过：`i18n.test.jsx`（2 例）、`hooks.test.jsx`（1 例）、`LocalDataCatalogPanel.test.jsx`（1 例）、
`QualityReviewPage.review.test.jsx`（V3-10）、`frontendEvidence.review.test.jsx`（R5-6/9/10）
在撤销对应修复后各自失败。

未验证：真实浏览器（Firefox/Safari）下载行为、`window.__PRIMER_API_BASE__` 的启动器端到端、后端 HTTP 层 422/500 实跑。

## 5. 回滚单元

| 回滚单元 | 文件 |
|---|---|
| R1 后端错误基类 | `primer3/web/errors.py`、`tests/test_app_errors.py` |
| R2 本地目录契约 | `frontend/src/features/genome/LocalDataCatalogPanel.jsx`、`frontend/src/shared/api/hooks.js`、`primer3/web/schemas/local_data.py`、两个对应测试 |
| R3 导出下载 | `frontend/src/features/thermo/ThermoPage.jsx`、`frontend/src/features/results/QualityReviewPage.jsx`、`frontend/src/shared/api/hooks.js`（`getExportUrl`）、对应测试 |
| R4 i18n 替换 | `frontend/src/shared/lib/i18n.jsx`、`frontend/src/shared/lib/i18n.test.jsx` |
| R5 构建产物 | `primer3/web_assets/**`（由 `scripts/sync-web-assets.mjs` 生成） |
