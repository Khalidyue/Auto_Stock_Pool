# Provider Upgrade Note

## Scope
- 保持现有 `Local*Provider` 类名和 provider interface 不变。
- 在 `src/auto_stock_pool/providers/` 新增可扩展 provider chain、catalog、HTTP JSON backend、schema mapping。
- 现有 `run-daily` / `run-backtest` 默认仍走 `configs/sources.yaml` 的 local-file fixtures，不改变冻结的策略主干行为。

## What Changed
- `data_ingest/local_file.py` 现在不再假设只有本地文件，而是通过 `ProviderChain` 读取 `primary -> secondary -> manual_import`。
- 新增 `configs/providers.yaml` 作为 provider registry，用于描述真实 provider alias、schema、timeout、retry、cache、stability tier、fallback notes。
- 新增统一 schema mapper，确保 announcements、market_bars、capital_flow、northbound 在进入 normalize / strategy 前先收敛为 canonical raw shape。
- 新增 `http_json` backend scaffold，支持：
  - timeout
  - retry
  - file cache
  - data_path extraction
  - provider_ref indirection

## Runtime Behavior
- 默认行为不变：`configs/sources.yaml` 仍指向 fixture local files。
- 若后续把某个 `sources.<capability>.primary.kind` 改为 `provider_ref`，并把 `path` 设为 `configs/providers.yaml` 中的 alias，pipeline 无需改动即可切换 provider。
- provider 返回空数据或抛出 fetch/data 错误时，chain 会自动尝试 secondary，再尝试 manual_import。
- schema mapping 失败或关键字段缺失会在 provider 层 fail fast，不允许把坏字段直接泄漏到策略层。

## Stability Tiers
- `official_structured`: 结构稳定、适合作为主源，但仍需字段监控。
- `api_like`: 接口可编程，但可能未签约或缺乏严格 SLA。
- `dynamic_web`: 受页面改版、反爬、JS 渲染影响，不可作为唯一闸门真源。
- `manual_import`: 研究终端导出或人工校验导入，适合 fallback 和追责复盘。

## Dynamic-Web Fallback Strategy
- announcements:
  - Primary: 交易所/结构化公告 API
  - Secondary: 动态网页接口
  - Fallback: 手工导入公告清单
- market_bars:
  - Primary: 稳定日线 API 或本地落库
  - Secondary: 可编程接口
  - Fallback: 券商/终端导出 CSV
- capital_flow:
  - Primary: 终端/供应商结构化接口
  - Secondary: 动态网页接口
  - Fallback: 分析终端导出，缺失时候选保持 `PENDING_SECONDARY`
- northbound:
  - Primary: 官方持股明细
  - Secondary: 结构化摘要接口
  - Fallback: 手工导入持股变化表

## Known Limitations
- 当前 repo 运行环境无网络，真实 HTTP provider 仅提供 adapter scaffold，未在 CI 中直连验证。
- `http_json` backend 目前只实现 JSON payload 路径抽取；若目标源是 HTML 表格或 JS 渲染，需要在 provider registry 上层加专用抓取器。
- `ProviderChain` 目前默认静默回退并返回空列表；更细的运行日志与 metrics 应由 runtime/storage agent 接入。
