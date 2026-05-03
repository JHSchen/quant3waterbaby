# 方法论: 当模型不支持 WebSearch 时，用 Bash + 免费 API 替代

## 元信息

- **ID**: 002
- **领域**: agent-design
- **日期**: 2026-05-02
- **来源**: quant-trader agent v2 → v3 工具链升级
- **标签**: 工具降级, Bash fallback, 免费API, 实时数据

## 问题

quant-trader v2 声明了 WebSearch 和 WebFetch 作为主要数据获取工具，但当前模型（DeepSeek-V4-pro）不支持这两个工具。导致复盘时无法搜索外部基准数据，退回到只分析用户提供的原始数字——这正是方法论 001 "无基准不分析"所警告的情况。

## 方案

将 agent 的数据获取完全切换到 Bash 工具链：

1. **实时行情**：用 `curl` 调用新浪财经免费 API (`hq.sinajs.cn`)，需加 `Referer` header。覆盖上证/沪深300/深证/创业板/科创50 五大指数
2. **基金净值**：用 `curl` 调用东方财富基金估算 API (`fundgz.1234567.com.cn/js/<code>.js`)，返回 JSONP
3. **计算与归因**：用 `python3 heredoc` 做所有数据处理
4. **历史数据**：依赖训练数据中已知的年度表现作为估算参照

核心脚本：`workspaces/_shared/scripts/fetch_market_data.py`，封装了上述 API 调用，提供 `benchmark`、`fund`、`index_json` 三个子命令。

## 提炼的原则

**"声明依赖不如提供 fallback"**

Agent 定义中不要只声明"理想工具"（WebSearch/WebFetch），必须同时提供该工具不可用时的替代方案。否则 agent 在受限模型下会静默退化。

## 适用场景

- 所有需要在受限模型环境下获取外部数据的 agent
- 数据源是结构化的、有公开免费 API 的场景（金融数据、天气、汇率等）
- 不适合：需要语义搜索、非结构化网页解析的场景

## 反例

如果 agent 只声明 WebSearch 但模型不支持：复盘时跳过 Step 0，回到"只分析用户数据"的状态。用户问"我跑输大盘了吗"→ agent 回答"我无法搜索大盘数据"→ 复盘失败。
