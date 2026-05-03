# 方法论: Agent 工作空间物理隔离

## 元信息

- **ID**: 007
- **领域**: agent-design
- **日期**: 2026-05-03
- **来源**: 全项目架构重构 — 从 `data/quant/` 单目录混用迁移到 `workspaces/<agent>/` 独立隔离
- **标签**: 工作空间隔离, 目录结构, 多agent架构, 主agent边界

## 问题

项目有三个子 agent（quant-trader、ai-sector-strategy、review-ask-agent），但所有数据全部混在 `data/quant/` 下。复盘报告、AI 赛道 watchlist、共享 Python 脚本、样例 CSV 全部共处一个目录树，没有任何 agent 边界。

具体症状：
- **归属混乱**：`data/quant/reviews/` 是 quant-trader 的产出，`data/quant/watchlist/` 是 ai-sector-strategy 的资产，但它们在同一个父目录下，看起来像一个 agent 的数据
- **共享脚本无处安放**：5 个 Python 脚本被 quant-trader 和 ai-sector-strategy 共用，但它们和 agent 专属数据混在一起
- **主 agent 边界模糊**：`.claude/skills/` 和 `.claude/methodology/` 是主 agent 的专属资源，但没有明确标注，容易被子 agent 误用
- **新增 agent 无章可循**：daily-task 和 physics-research 规划已久但没有自己的工作区，因为 `data/` 下没有对应目录

根因：项目初期只有一个 quant agent 时 `data/quant/` 足够，但随着 agent 数量增长到 3+，单目录混用模式自然崩坏。这不是某个 agent 的设计缺陷，而是**多 agent 系统的架构层面缺失**。

## 方案

实施物理层面的工作空间隔离：

1. **新建 `workspaces/` 顶层目录**，与 `.claude/`（主 agent）平级，从命名上区分主 agent 和子 agent 的领地
2. **每个子 agent 一个独立目录**：`workspaces/quant-trader/`、`workspaces/ai-sector-strategy/`、`workspaces/review-ask-agent/`
3. **共享资源用 `_shared` 前缀明确标记**：`workspaces/_shared/scripts/` 存放多 agent 共用的 Python 脚本，下划线前缀使其在文件列表中排在首位
4. **将 agent 专属数据从旧位置迁移**：records、reviews → quant-trader；watchlist → ai-sector-strategy
5. **为规划中的 agent 预建工作区 stub**：`workspaces/daily-task/` 和 `workspaces/physics-research/`，含 README 说明当前状态
6. **全局更新 ~50 处路径引用**：Python docstring、agent 定义中的命令示例、文件结构章节、方法论记录、复盘报告内链

## 提炼的原则

**"Agent 工作空间必须在物理层面隔离，边界模糊等价于没有边界。"**

具体展开为三条子原则：

### 1. 一 Agent 一目录
每个 agent 的数据全部放在自己的命名空间下。agent A 永远不需要进入 agent B 的目录查找自己的产出。新增 agent 时，第一件事就是 `mkdir` 它的工作区。

### 2. 共享资源显式标注
多个 agent 共用的资源（脚本、配置、数据源定义）必须放在显式标注的共享区（如 `_shared/`），不允许任何 agent 把共享资源藏在自己的目录里。

### 3. 主 agent 与子 agent 物理分离
主 agent 的配置、skills、方法论文库、记忆全部在 `.claude/` 下；子 agent 的工作数据全部在 `workspaces/` 下。两者永不交叉。子 agent 定义文件（`.claude/agents/*.md`）放在主 agent 一侧，因为它们是"元文件"——主 agent 用它们来调度子 agent，子 agent 不修改自己的定义文件。

## 适用场景

- 任何有 3 个或以上子 agent 的项目
- 新增 agent 时：先建工作区再写定义
- agent 之间需要共享脚本但不应共享产出的场景
- 主 agent 有自己独立的知识沉淀体系（methodology、memory、skills）且必须与子 agent 数据隔离

## 反例

如果不遵循这个原则：

- **路径地狱**：每个 agent 定义文件里写着 `data/quant/scripts/` 但只有部分脚本属于自己，agent 运行时可能读错文件
- **重构困难**：想给 ai-sector-strategy 加一个 `scans/` 目录，但 `data/quant/` 下已经有 8 个子目录，加在哪？和其他 agent 的数据怎么区分？
- **删除风险**：以为某个文件是 quant-trader 的临时文件就删了，实际是 ai-sector-strategy 的 watchlist
- **主 agent 污染**：子 agent 把阶段性产出写到 `.claude/skills/` 或 `.claude/methodology/` 下，污染主 agent 的知识库

具体反例来自本次重构前的 `data/quant/` 状态：3 个 agent + 共享脚本的 11 个文件混在一个目录树下，没有任何方式能区分哪个文件属于哪个 agent。
