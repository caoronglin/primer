# D509 引物设计平台 · Wiki 首页

> 这一页是给「想用、想改、想知道它凭什么给结论」的人准备的目录。
> 仓库内文档是唯一事实来源；Wiki 只做入口与速查，不复制结论。

**版本**：v3.9.3 ｜ **形态**：本地单用户 Web 应用（FastAPI + React + 内置 Primer3 2.6.1）
**定位**：所有计算在你自己的机器上完成，序列不离开本机。

---

## 1. 我要用

| 目标 | 页面 | 文档 |
|---|---|---|
| 5 分钟出第一批引物 | 引物设计（单）`#/primer-design` | [使用手册 第 2 节](docs/USER-GUIDE.md#2-第一次使用5-步) |
| 一批模板一起设计 | 引物设计（多）`#/batch` | [使用手册 第 7 节](docs/USER-GUIDE.md#7-批量设计-batch) |
| 判断引物会不会脱靶 | 特异性检查 `#/specificity` | [使用手册 第 5 节](docs/USER-GUIDE.md#5-特异性检查-specificity) |
| 上传基因组、按基因取 CDS | 模板库 `#/genome` | [使用手册 第 6 节](docs/USER-GUIDE.md#6-模板库-genome) |
| 环状模板删除/线性化后扩增 | 环状扩增 `#/outward` | [使用手册 第 11 节](docs/USER-GUIDE.md#11-环状扩增-outward) |
| 克隆方案酶切自查 | 克隆检查 `#/cloning` | [使用手册 第 9 节](docs/USER-GUIDE.md#9-克隆检查-cloning) |
| 密码子优化 / 合成约束 | 合成优化 `#/synthesis` | [使用手册 第 10 节](docs/USER-GUIDE.md#10-合成优化-synthesis) |
| 出错、排队、进度丢了 | 任务历史 `#/jobs` | [使用手册 第 12 节](docs/USER-GUIDE.md#12-任务历史-jobs) |

应用内还有可搜索帮助页：`#/usage`。

---

## 2. 三条不能含糊的语义

1. **筛查必须显式开启。** `screen_specificity` 默认 `false`；未开筛的结果是 `not_requested`/`not_screened`，**不是通过**。
2. **坐标三套体系。** Primer3 区间 0-based 半开；GFF/GTF 1-based 闭区间；BED 0-based 半开。
3. **证据分层。** Primer3 打分 = 候选像不像引物；BLAST 命中 = 在当前参考下可能结合；两者都不是湿实验结果。

`not_screened`、`unavailable`、截断、失败，**永远不会**被渲染或记成 `pass`。

---

## 3. 我要装

```bash
pip install -e . && primer                  # http://127.0.0.1:8000
docker compose up --build                   # http://localhost:8000

pip install -e ".[cloning]"                 # 虚拟酶切（Biopython）
pip install -e ".[synthesis]"               # 合成优化（dnachisel + numpy + biopython）
python scripts/prepare_tools.py             # 取并校验宿主平台 BLAST+
```

没有 BLAST/Bowtie 时应用照常工作，对应能力报 `unavailable`，不会假装通过。
细节：[README 中文速览](README.md#中文)、[配置项](README.md#configuration-配置项)。

---

## 4. 我要改

| 目标 | 入口 |
|---|---|
| 本地开发、跑门禁 | [开发指南](docs/DEVELOPMENT.md) · [环境细节](docs/operations/development.md) |
| 看模块职责 | [架构总览](docs/architecture/overview.md) · [图解](docs/architecture/visual-guide.md) |
| 查接口与字段 | [API 摘要](docs/api/openapi.md) · [运行时契约](docs/api/runtime-contract.md) |
| 后端函数级参考 | [backend-reference](docs/api/backend-reference.md)（AST 生成） |
| 协作约定 | [AGENTS.md](AGENTS.md) |
| 文档状态与历史 | [docs/README.md](docs/README.md) |

改 `Settings` 字段必须同步 README 配置表与 `.env.example`；改前端必须同步 `primer3/web_assets` 并让
`git diff --exit-code -- primer3/web_assets` 干净——这两条都有测试盯着。

---

## 5. 我要运维

| 目标 | 文档 |
|---|---|
| 后台常驻 / systemd | [开发指南 §2](docs/DEVELOPMENT.md#2-跑起来) · `scripts/serve.sh` |
| 容量、并发、内存/磁盘预算 | [capacity-and-runtime](docs/operations/capacity-and-runtime.md) |
| 大文件上传与索引 | [large-files](docs/operations/large-files.md) |
| 打包（Docker / 便携包） | [packaging](docs/operations/packaging.md) |
| CI 分工（GitHub Actions + CNB） | [ci-cd](docs/operations/ci-cd.md) |
| 发布门禁与清单 | [release-readiness](docs/operations/release-readiness.md) |
| 安全边界与部署红线 | [SECURITY.md](SECURITY.md) |

---

## 6. FAQ 速查

**结果说「未筛查」？** 开关没开，这是故意的。
**BLAST 不可用？** 装到 `bin/blast/` 或设置 `PRIMER_BLASTN_BIN`，不可用不会被当成通过。
**同一基因换个参考结论变了？** 正常。特异性结论永远相对某份参考。
**坐标对不上？** 先确认三套坐标体系别混用。
**提交返回 429？** 队列满了，响应带 `Retry-After`，等一下重试，别并发重传。
**能多人共用吗？** 不能。没有鉴权和限流，保持 `127.0.0.1`，共享必须自带认证 TLS 反向代理。

完整 FAQ：[使用手册 第 14 节](docs/USER-GUIDE.md#14-常见问题)。

---

## 7. 许可

GPL-2.0，与 Primer3 一致。详见 [README 许可](README.md#许可--license)。
