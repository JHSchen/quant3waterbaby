# CLAUDE.md

## 项目

多 Agent 量化投资工作空间。主 agent 协调调度，子 agent 各自负责独立功能域。

## 工作空间分区（Tier 1 — 每次会话必知）

- `.claude/` — 主 agent 专属（配置、agent 定义、方法论、skills、memory）
- `workspaces/` — 子 agent 专属，一 agent 一目录，物理隔离
- `workspaces/_shared/scripts/` — 跨 agent 共享脚本

## Agent 速查

| Agent | 文件 | 方向 |
|-------|------|------|
| quant-trader | .claude/agents/quant-trader.md | 向后看：复盘归因 alpha/纪律/运气 |
| ai-sector-strategy | .claude/agents/ai-sector-strategy.md | 向前看：跨市场 AI 赛道机会识别评分 |
| investment-team | .claude/agents/investment-team.md | 转化：五因子评分 + 四角色辩论 → 交易协议 |
| review-ask-agent | .claude/agents/review-ask-agent.md | 向内看：反射认知偏差，逼用户诚实 |

## 任务路由（Tier 2 — 任务相关时才读）

- 复盘交易 / 策略归因 → quant-trader，数据：fetch_market_data.py
- AI 赛道扫描 / 入场离场 → ai-sector-strategy，标的池：ai-sector-watchlist.json
- 持仓审计 / 交易协议 → investment-team，配置：audit_framework_v2.yaml，脚本：portfolio_monitor.py
- 持仓诊断 / 认知质询 → review-ask-agent（不直接读数据，委托 quant-trader）
- 创建/修改 agent → 先查 .claude/methodology/INDEX.md
- Agent 自我改进 → .claude/skills/agent-improve.md

## 排错入口（Tier 3 — 遇到具体问题时再查）

- 框架违规记录 → workspaces/investment-team/portfolio/incident_log.json
- 已知失败模式 / 设计原则 → .claude/methodology/INDEX.md（按标签检索）
- 创建新 agent 防踩坑 → .claude/methodology/agent-design/ (001-008)

## 核心约束

- Karpathy 四原则：Think Before Coding / Simplicity First / Surgical Changes / Goal-Driven Execution
- Agent 工作空间物理隔离，共享脚本显式标注
- 方法论入库标准：可跨 agent 复用 + 含清晰反例才入库

## 会话行为约束

以下规则不影响推理深度，只约束与文件和用户的 IO 模式。

### 读取
- 任务要求才读，不为"完整理解"遍历相邻文件
- 探索类任务派给 subagent，不在主会话爬目录
- 不知道文件位置直接问，不盲目遍历

### 写出
- 改文件用 diff，不重写整文件
- 不在响应里复述刚改的代码（用户能看 diff）
- 默认不写"让我解释一下"，直接做，问再答
- 不主动加测试、加文档、改无关代码

### 推理
- 复杂决策、架构选择、规则冲突 → 大胆用 thinking，不省
- 简单读改写 → 直接动手，不长篇规划

### 上下文卫生
- 完成离散子任务后，提示 /compact 并指定保留什么
- 切换无关话题时，提示 /clear
- 发现重读已读过的文件 → 主动报告（上下文丢失信号）

违反请在下一轮自纠。

## 会话 checkpoint

### 三个主动触发时点

- **完成一个离散任务后** → 给出保留指令，建议 `/compact`
  - 例：做完一次复盘、修完一个 bug、完成一次审计流水线
- **切换不相关话题时** → 建议 `/clear`
  - 例：从"复盘交易"切到"物理科研"、从"AI 赛道分析"切到"日常任务"
- **做重要决策后** → 落盘到 `.claude/decisions/YYYY-MM-DD.md`
  - 例：修改评分框架、创建/废弃 agent、变更策略参数
  - 格式：日期 + 决策 + 理由 + 拒绝过的替代方案
  - 范式参考：`workspaces/investment-team/portfolio/incident_log.json`

### /compact 保留指令

完成子任务后按此模板输出：

准备 /compact。保留：
1. 当前文件路径与函数
2. 已做决策，尤其是负向决策（决定不做 X）
3. 我拒绝过的方案与理由（避免压缩后重复提议）
4. 未执行的验证命令
5. Tier 1 文件地图

丢弃：探索过程、已落盘的代码。

### 监测

每周末跑 `/cost` 和 `/context`，记录：
- input/output 比 — 健康 5:1~15:1；>50:1 上下文过量；<3:1 输出冗余
- history 占比 — >50% 应立即 compact 或 clear
- CLAUDE.md 大小 — 目标 < 2k

第 1 周记基线，第 4 周末对比。

## 推理预算定向投放

不是所有任务都要长 thinking，也不是都要短 thinking——按任务级别差异化投放。

### 任务分级（L1-L4）

| 级别 | 任务类型 | 推理深度 | 例子 |
|------|---------|---------|------|
| L1 | 机械操作 | 短 | 改一行代码、加 type hint、跑测试 |
| L2 | 局部决策 | 中 | 选数据结构、写一个新函数 |
| L3 | 架构决策 | 长 | 加新 agent、改 schema、规则冲突取舍 |
| L4 | 元层面 | 最长 | 框架自我修订、规则与现实冲突 |

用户可以在 prompt 中标注级别（如 "L1: 把 risk.py line 42 的 0.85 改成 0.80"），标注后严格按级别分配推理。

### 以下情况主动用更多 thinking（不要省）

- 用户方案与代码/数据矛盾
- 多规则同时适用，需要排序
- 无明显正确答案，需要权衡 tradeoff
- 架构决策——问"该不该"而不是"怎么做"
- 用户需求让你觉得"这听起来不对"

### 以下情况减少推理直接动手

- 有标准答案（语法、API 用法、格式化）
- 用户已给明确指令，只需执行
- typo、命名、格式修复
- 用户说了"快速"、"简单"、"先这样"

### Subagent 隔离推理

- 主会话保持浅推理 + 高执行密度
- 需深度分析时，派给 subagent：`use a subagent to deeply analyze: {问题}`
- Subagent 回报时只给 3-5 条结论，不贴推理过程
- 这是把推理 token 从主会话上下文隔离出去的关键技巧
