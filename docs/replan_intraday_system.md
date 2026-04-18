# 盘前候选池 + 盘中事件驱动盯盘系统重规划

## 目标重定位
当前仓库的强项是盘前静态候选池、次日核验、paper preview 和离线回放。新的产品主目标不是继续增强日频池，而是把现有能力下沉成盘前子系统，并围绕它搭建盘中事件驱动主系统：

`盘前种子池 -> 盘中事件流 -> 动态状态机 -> 综合评分 -> 分层提醒 -> 防守建议 -> 盘中回放与归因`

## 可直接复用
- 现有 `run-daily`、`PrimaryStrategyEngine`、`DailyPipeline` 继续负责盘前候选生成。
- 现有 `providers / schemas / storage / runtime / observability` 继续作为共享基础设施。
- 现有 provider health、fallback、manual review、manifest 和 review queue 上升为全局治理能力。
- 现有 `run-backtest` 的“可回放、可审计、避免 future leak”原则直接迁移到盘中回放。
- 现有 paper-only guard 保持不变。

## 需要降级为子系统的部分
- 日频候选池不再是产品主干，而是盘前 seed subsystem。
- `PENDING_SECONDARY / APPROVED / PAPER_ORDER_QUEUED` 保留给盘前审批流，不再充当盘中信号状态机。
- `re-verify` 继续服务盘前输入质量复核，不扩展为盘中主状态机。
- `paper order preview` 保留为建议输出格式器，不再是系统终点。

## 新的系统拆分
1. 盘前候选池子系统
2. 盘中事件接入层
3. 盘中市场状态层
4. 动态信号状态机
5. 综合评分引擎
6. 分层提醒引擎
7. 防守与半自动执行建议层
8. 盘中回放与归因层
9. operator / 人工接管层

## 推荐目录结构
```text
src/auto_stock_pool/
├─ premarket/
│  ├─ adapters/
│  ├─ orchestration/
│  ├─ strategy/
│  └─ verification/
├─ intraday/
│  ├─ session/
│  ├─ events/
│  ├─ market_state/
│  ├─ state_machine/
│  ├─ scoring/
│  ├─ alerts/
│  ├─ defense/
│  ├─ replay/
│  ├─ attribution/
│  └─ operator/
├─ providers/
├─ schemas/
├─ storage/
├─ runtime/
├─ observability/
├─ config/
└─ domain/
```

第一阶段不做大搬家，先通过 `premarket` facade 和 `intraday` 新骨架完成边界切分。

## 保留 / 冻结 / 逐步替换
### 保留
- `providers / schemas / storage / runtime / observability / config`
- `run-daily / run-backtest / re-verify`

### 冻结
- `strategy_spec.md` 视为盘前静态候选池规范
- `src/auto_stock_pool/strategy/engine.py`
- `src/auto_stock_pool/gate/verifier.py`
- `src/auto_stock_pool/orchestration/pipeline.py`

### 逐步替换
- 顶层 CLI 增加 `build-premarket-seed`、`run-intraday-session`、`replay-session`
- 后续补充独立的盘中 replay/attribution，不直接替换现有日级 backtest
- 后续新增 `docs/intraday_system_spec.md` 作为盘中新规范，然后再修订 `AGENTS.md`

## MVP 与第一阶段边界
### MVP 必做
- 从现有日频输出构建 `SessionSeed`
- 接入分钟线/快照级事件流
- 建立最小信号状态机：`IDLE / WATCH / ARMED / TRIGGERED / DEFENSE / INVALIDATED`
- 建立综合评分 `ScoreSnapshot`
- 支持 3 类提醒：观察、触发、防守
- 只输出半自动执行建议，不接自动交易
- 记录事件、状态、分数、提醒、建议，支持 deterministic replay

### 第一阶段不做
- 真实自动交易
- GUI 自动化
- 全量 L2 / 逐笔撮合
- 多策略编排
- 复杂前端

### 第一阶段完成标准
- 可以从盘前 seed 驱动一段完整盘中会话回放
- 同一输入下提醒和建议稳定复现
- 每个提醒都能追溯到 seed、事件、状态迁移和分数变化
- 任何缺口、错位、源冲突默认 suppress 或 pending，不 silent pass

## 风险点
- 实时数据：延迟、断流、午休、停牌、源冲突、staleness
- 状态机：状态爆炸和散落 if/else
- 提醒：重复轰炸、误报、阈值漂移
- 执行建议：语义模糊被误当自动交易
- future leak：盘后字段渗入盘中判断
- 回放：线上与回放逻辑不一致

## 按优先级排序的路线图
1. 冻结现有日频子系统边界，并新增盘中规范文档
2. 新增 `PremarketSeed`、`EventEnvelope`、`MarketState`、`SignalTransition`、`ScoreSnapshot`、`AlertDecision`、`ReplayFrame`
3. 建立 `run-intraday-session` 与 `replay-session` 最小入口
4. 用分钟级事件跑通状态迁移、提醒和建议闭环
5. 做盘中 replay / attribution
6. 再扩展 operator review 与小流量真实 provider 试运行
