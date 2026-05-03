# CLAUDE.md

## 项目概述

多 Agent 工作空间，核心用途：量化投资监控复盘、复杂日常任务处理、物理科研与学习。工作方式：主 agent 协调调度，子 agent 各自负责独立功能域。

## 目录结构

```
waterbaby_cc/
├── .gitignore              # 保护敏感文件（.env 等）
├── CLAUDE.md               # 主 agent 指令（本文件）
├── .claude/                # 【主 agent 专属】不与子 agent 数据混用
│   ├── settings.json        # 项目级权限与配置
│   ├── settings.local.json  # 本地敏感配置（不入版本控制）
│   ├── agents/              # 子 agent 定义（元文件，主 agent 管理）
│   │   ├── quant-trader.md
│   │   ├── ai-sector-strategy.md
│   │   └── review-ask-agent.md
│   ├── skills/              # 主 agent skills（如 agent-improve）
│   ├── methodology/         # 方法论文库（主 agent 沉淀）
│   └── memory/              # 持久化记忆（自动生成）
└── workspaces/             # 【子 agent 专属】完全独立于 .claude/
    ├── _shared/scripts/     # 共享脚本（多 agent 共用）
    ├── quant-trader/        # quant-trader 工作区
    ├── ai-sector-strategy/  # ai-sector-strategy 工作区
    ├── review-ask-agent/    # review-ask-agent 工作区
    ├── daily-task/          # 日常任务工作区（待创建）
    └── physics-research/    # 物理科研工作区（待创建）
```

## 子 Agent 约定

### 创建新 agent 的规范

1. 在 `.claude/agents/<name>.md` 创建 agent 文件
2. Agent 文件必须包含：专属角色定义、可调用的工具范围、输出格式要求
3. 每个 agent 独立工作，通过主 agent 协调
4. Agent 名称用 kebab-case，文件名与用途一致

### 当前 agent 规划

| Agent | 文件 | 用途 | 状态 |
|-------|------|------|------|
| quant-trader | `.claude/agents/quant-trader.md` | 量化策略监控、复盘分析、信号跟踪 | 已创建 |
| ai-sector-strategy | `.claude/agents/ai-sector-strategy.md` | 跨市场 AI 赛道策略，入场/离场决策 | 已创建 |
| review-ask-agent | `.claude/agents/review-ask-agent.md` | 持仓诊断顾问，反射式质询，逼用户对自己诚实 | 已创建 |
| daily-task | `.claude/agents/daily-task.md` | 复杂多步骤日常任务拆解与执行 | 待创建 |
| physics-research | `.claude/agents/physics-research.md` | 物理问题推导、文献理解、学习计划 | 待创建 |

## Karpathy Skills（精简版）

### 1. Think Before Coding

- 先陈述假设，不确定就问
- 多种解释时列出来，不要默默选一个
- 有更简单的方案就说出来

### 2. Simplicity First

- 只写被要求的功能，不加额外特性
- 不为单次使用写抽象层
- 不要为不可能的场景加错误处理
- 能缩到 50 行就不要 200 行

### 3. Surgical Changes

- 只改你该改的，不顺手"优化"相邻代码
- 不重构没坏的东西
- 匹配已有代码风格
- 你的改动造成的孤儿引用要清理，但不要删预先就存在的死代码

### 4. Goal-Driven Execution

- 把任务转化为可验证的目标
- 多步骤任务先说计划再执行
- 强的成功标准让你能独立闭环，弱的标准会让你反复来问

---

**这些准则有效的标志：** diff 中没有不必要的改动，更少因过度设计而重写，提问在实现之前而非犯错之后。

## Agent 自我改进（agent-improve skill）

每次子 agent 完善后，必须把改进过程沉淀到方法论文库，形成自举循环。

### 改进循环

```
发现缺口 → 分析根因 → 升级 agent 定义 → 记录方法论 → 验证
```

### 规则

- **新建 agent 前**：查看 `.claude/methodology/INDEX.md`，检查是否有相关方法论
- **大改 agent 前**：搜索 INDEX 中相关标签
- **每次改进后**：在 `.claude/methodology/` 下创建方法论记录，遵循 `templates/METHOD.md` 模板
- **入库标准**：只有提炼出**可跨 agent 复用的原则**且**有清晰反例**时才入库；typo 或格式调整不用入库

### 相关文件

- Skill 定义：`.claude/skills/agent-improve.md`
- 方法论文库：`.claude/methodology/`
- 模板：`.claude/methodology/templates/METHOD.md`
