# Batch 0 交付报告

**结论：PASS WITH WARNINGS** · 验收日期：2026-12-07（UTC+08:00）

面向项目维护者与技术审核者。Batch 0 的架构、逻辑模型、数据合同和工程骨架已完成，必需的单元测试和 Ruff 均实际执行通过。Docker 引擎不可达、PostgreSQL 未确认、Git 未初始化；这些不阻断本批。没有生成数据、执行清洗或计算指标，没有产出任何业务分析结论。

## 实际完成与文件清单

工作区开始时为空。以下文件均为新增，没有改写既有项目文件；不含被 Git 忽略的工具缓存。

| 类别 | 文件 |
|---|---|
| 根目录与工程配置 | [README.md](../README.md)、[pyproject.toml](../pyproject.toml)、[pytest.ini](../pytest.ini)、[.gitignore](../.gitignore)、[.env.example](../.env.example)、[configs/config.toml](../configs/config.toml) |
| 审计与开发规范 | [environment-audit.md](environment-audit.md)、[development-guide.md](development-guide.md)、[batch-0-completion-report.md](batch-0-completion-report.md)、[environment_check.py](../scripts/environment_check.py) |
| 架构与数据合同 | [architecture.md](architecture.md)、[data-dictionary.md](data-dictionary.md)、[event-tracking-spec.md](event-tracking-spec.md)、[user-tag-system.md](user-tag-system.md)、[metric-definitions.md](metric-definitions.md) |
| Python 骨架 | [包入口](../src/harmony_intelligence/__init__.py)、[配置加载](../src/harmony_intelligence/common/config.py)、[基础事件 Schema](../src/harmony_intelligence/common/event_schema.py) |
| 单元测试 | [包导入](../tests/unit/test_package.py)、[配置](../tests/unit/test_config.py)、[事件 Schema](../tests/unit/test_event_schema.py)、[数据字典](../tests/unit/test_data_dictionary.py) |
| 目录约定 | [sql/README.md](../sql/README.md)、[data/README.md](../data/README.md) |

## 技术架构与数据设计结论

- **架构**：以合成源到 ODS 接收、DWD 标准事实、DWS 主题汇总、ADS 指标发布为主链路；画像/标签读明细与汇总，分群和应用服务延后。两张 Mermaid 架构图分别说明系统模块和正常/异常数据流。Python 骨架只实现配置与 envelope 检查；无采集任务、DDL、业务报表、API 或仪表盘。
- **数据模型与埋点**：八张核心逻辑表另加可选场景维度；应用以 `(app_id, app_version)` 引用；十类事件具独立属性合同。事件时间和接收时间分离，UTC 入仓、上海业务日；事件 ID 全局唯一。匿名保持事件当时身份，会话不跨应用/设备，成功通知不能逆向把历史匿名事件归给用户。
- **标签**：五类共 21 个 v1 标签，定义阈值、依赖、刷新、缺失、有效期和修订。多值按单值分行；五个生命周期布尔标签由同一互斥状态派生。在线结果以数据日次日上海 06:00 为锚点、TTL 24 小时；审计发布时点与业务有效时点分开。
- **指标**：16 项覆盖用户规模、活跃、留存、转化和价值。MAU 按 30 个业务日跨日去重；留存按首个成功注册 cohort；ARPU 用活跃分母、ARPPU 用正额付费分母；LTV 只定义成熟 cohort 的 D0–D29 可观测 CNY 收入，不外推终生价值。分群比较和 A/B 只定义未来接口。

### 清洗决策对未来统计的影响（本批无实测行数）

| 决策 | 对总量的预期影响 |
|---|---|
| 标准化为 UTC，按上海时间划业务日 | 不改合法事件总量，但跨午夜可改变各日归属 |
| 非法结构、隐私违规、未知主体或引用冲突 | 不进入 DWD 合法事实；仅记录符合隐私边界的隔离原因 |
| 精确重放和同 ID 冲突 | 均不新增事实；冲突不覆盖首条，接收记录可供审计 |
| 到达早于业务日结束后 72 小时 | 可进入默认线上计算并重算；达到或超过截止的合法事件仍可保留明细，不加默认指标，须审批回补 |
| 保留合法匿名，不事后回绑 | 可计入适用设备、应用、会话统计；不增加已识别用户 UV 或用户收入 |
| 首个合格成功交易全局去重 | 重报不额外增加活跃或收入；非 CNY 不计入收入，零元成功不增加付费用户数，退款不在此合同内 |

## 环境与验收结果

实测 Windows 11 家庭中文版 22H2、PowerShell 5.1、Python 3.14.7（另有 3.12、3.11 和 Miniforge）、RTX 4060 Laptop GPU / NVIDIA 566.26。Compose v5.1.4 可用，但 Docker 默认和备用引擎管道均不可达；未确认可用的本地 PostgreSQL 或 `psql`；Git 2.55.0 已可用但当前不是仓库。详细探针和处理建议见[环境审计](environment-audit.md)。

| 命令 | 实际结果 |
|---|---|
| `python scripts/environment_check.py` | 退出 0，输出逐项实测。退出 0 不代表可选外部服务全部可用 |
| `python -m pytest -q` | 退出 0，`32 passed`；无跳过。覆盖包导入、配置、基础事件 Schema、数据字典结构 |
| `ruff check .` | 原始 Git Bash PATH 无入口；首次模块检查发现一处 E501 并修复。使用现有用户级 Ruff、仅向子进程 PATH 加入 Scripts 后，原命令退出 0，`All checks passed!`；模块入口也通过 |

未新建虚拟环境或安装依赖；没有验证 PostgreSQL DDL、容器、API、标签与指标作业，因为本批未实现。另行复核了 11 个 Markdown 文件的本地链接，以及 2 个架构图代码块、10 类事件、21 个标签和 16 项指标的文档覆盖。已提供 Mermaid 源码；本机未安装 Mermaid CLI，未单独渲染，审核时可在支持 Mermaid 的 Markdown 查看器检查。

| 编号 | 验收结论 | 依据 |
|---|---|---|
| B0-01 | PASS WITH WARNINGS | 有真实 Windows 探针记录；部分后续基础设施不可用或未确认 |
| B0-02 | PASS | 模块与数据流图、输入输出、实现状态和数仓分层已交付 |
| B0-03 | PASS | 八个核心实体齐全，字段、键、来源、更新和敏感性有结构测试 |
| B0-04 | PASS | 十种事件和属性合同、隐私、重放及迟到原则已定义 |
| B0-05 | PASS | 五类 21 标签有可执行规则、缺失、更新与版本 |
| B0-06 | PASS | 16 个核心指标有公式、分母分子、SQL 思路及边界 |
| B0-07 | PASS | 已交付的目录有实际内容，后续模块不以空文件占位 |
| B0-08 | PASS | 三环境 profile，无硬编码数据库凭证，忽略 `.env` 与数据 |
| B0-09 | PASS | 32 项测试实际通过 |
| B0-10 | PASS | Ruff 实际执行通过，PATH 局限已记录 |
| B0-11 | PASS | README 区分 Implemented / Designed / Planned |
| B0-12 | PASS | 未提前实现 Batch 1、业务管道、标签引擎或指标作业 |

## 未解决问题与 Batch 1 前置条件

1. **人工批准范围**：先审核合成身份、事件字段、业务日、72 小时截止及幂等约定，再确认 Batch 1 的生成与原始接收范围。不接入真实数据。
2. **确认源数据契约**：确定会话起始时可注册资格来自哪个合成字段、如何证明完成观察（完成声明或明确最长观察期限），以及分区覆盖、冻结截点和回补修订如何标记；在这些输入到位前，不发布注册转化结果。
3. **确认本地环境**：选择现有解释器及项目独立环境。若 Batch 1 只使用受控目录落原始文件，Docker/PostgreSQL 不阻断；若之后要落库，维护者先确认连接方式、批准运行时并验证版本、引擎、磁盘和内存余量。无需为本批调整 Python、CUDA、驱动或系统 PATH。

## Git 提交建议

人工复核后再初始化本目录，确认提交身份与邮箱隐私，检查暂存内容不含 `.env`、数据或凭证。建议提交信息：`chore: initialize Batch 0 architecture and project foundation`。未初始化、未创建或切换分支、未提交、未创建远端、未推送 GitHub；未修改其他项目。等待人工审核后再进入 Batch 1。
