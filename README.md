# Harmony Ecosystem User Intelligence Platform

**鸿蒙生态用户画像与增长分析平台** · Batch 0 + Batch 1.1

面向项目维护者与技术审核者的独立数据工程项目。目标是用可复现的移动应用生态 **synthetic data（合成数据）**，验证从埋点、清洗与数仓到用户画像、标签、分群和增长口径的一整条工程链路。项目不接入鸿蒙内部数据，不声称代表真实生态，不提供真实业务结论，也不依赖其他项目。

## 功能状态

| 状态 | 内容 |
|---|---|
| Implemented | Python `src` 包、环境审计、配置、事件 envelope、合成用户/设备/应用/事件生成器、独立数据质量校验器、CLI、Pytest 与 Ruff |
| Designed | 10 类埋点合同、8 个核心逻辑实体、ODS/DWD/DWS/ADS 分层、五类标签、活跃/留存/转化/价值指标、注册转化成熟样本规则 |
| Planned | 正式采集服务、清洗与数仓落库、画像/标签引擎、RFM/K-Means 分群和风险预测、A/B 分析、FastAPI 与 Streamlit |

## 系统架构

```mermaid
flowchart LR
    E[合成数据生成 · 已实现] --> P[采集与处理 · 设计]
    P --> W[ODS → DWD → DWS → ADS · 设计]
    W --> U[画像与标签 · 设计]
    U --> G[分群与增长分析 · 规划]
    W --> G
    G --> V[FastAPI / Streamlit · 规划]
    B[Batch 0/1.1：合同 / 生成器 / 校验器 · 已实现] -.合同与数据.-> P
```

完整数据流、异常分支与每层输入/输出见 [技术架构](docs/architecture.md)。

## 技术栈与环境要求

- 当前：Python 3.11–3.14、标准库 `tomllib`、Pytest、Ruff；配置使用 TOML，生成器无第三方运行时依赖。Windows 审计使用 PowerShell。Docker、PostgreSQL、CUDA、GPU 都不是生成器运行前置条件。
- 未来：PostgreSQL、FastAPI、Streamlit；分析依赖随对应批次再批准引入。实测软件和资源状态见 [环境审计](docs/environment-audit.md)。

## 安装与测试

项目根目录下，若需要独立环境且已获准在本机安装项目依赖，可使用现有的 Python 创建仓库内 `.venv`（以下为 Windows PowerShell，无需激活或改 PATH）：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe scripts/environment_check.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
```

若当前解释器已具备 Pytest 和 Ruff，可直接运行本批验收，不需要安装项目包；Pytest 从 `src` 导入。若裸命令 `ruff check .` 不在 PATH，使用等价的 `python -m ruff check .`。

```text
python scripts/environment_check.py
python -m pytest -q
python -m ruff check .
```

生成并检查合成数据（默认写入被 Git 忽略的 `data/generated/`）：

```text
python scripts/generate_synthetic_data.py --profile small
python scripts/inspect_synthetic_data.py --input data/generated/small
python scripts/generate_synthetic_data.py --profile medium --seed 42 --output data/generated/medium_seed42
```

配置 profile 为 `small`、`medium`、`large`、`anomaly`。`anomaly` 仅用于验证异常隔离，不得与 clean 数据合并。

## 项目目录

| 路径 | 职责 |
|---|---|
| [src/harmony_intelligence/](src/harmony_intelligence/) | 可导入包；`common` 保存配置与事件基础合同，`generation` 保存 Batch 1.1 生成器与校验器 |
| [configs/](configs/) | Batch 0 环境参数与 Batch 1.1 的 small/medium/large/anomaly 生成 profile |
| [docs/](docs/) | 环境、模型、埋点、标签、指标、生成设计与交付记录 |
| [tests/unit/](tests/unit/) | 合同、生成器、行为模型、转化、校验器与可复现测试 |
| [tests/integration/](tests/integration/) | 写出/回读、CLI、配置 profile 与跨进程可复现测试 |
| [scripts/](scripts/) | 环境审计、生成与检查 CLI |
| [sql/](sql/) | 未来 DDL 与分层 SQL 约定；不伪造空 SQL 文件 |
| [data/](data/) | 本地原始、处理、数仓数据落盘约定；数据不提交 Git |

后续实现各批次时才创建 `ingestion`、`processing`、`warehouse/{ods,dwd,dws,ads}`、`profiling`、`tagging`、`segmentation`、`analytics`、`api` 和 `dashboard`。模块责任见架构文档；测试有真实需要时再创建集成及 fixture 目录。

## 路线图

| 批次 | 范围 |
|---|---|
| 0（已完成） | 架构与契约、项目骨架、开发与测试入口 |
| 1.1（本批） | 可复现合成用户/设备/应用/事件生成器、独立质量校验、CLI 与测试 |
| 1.2（待人工批准） | 模拟采集、属性校验及原始落盘协议 |
| 2（规划） | 清洗、幂等与迟到重算、数仓分层和指标输入 |
| 3（规划） | 画像快照、标签计算引擎、版本与过期 |
| 4（规划） | 分群、风险分析、留存漏斗与价值指标，A/B 数据合同与分析 |
| 5（规划） | FastAPI、Streamlit、部署与可观测性 |

## 数据隐私

事件 `source` 固定 `synthetic`；数据集、运行清单与后续 API/仪表盘沿用该标识。不得输入真实姓名、手机号、证件号、密码、支付凭证或真实鸿蒙内部信息。合成数据仍须遵守访问边界；演示结果不能外推到真实业务。

[数据字典](docs/data-dictionary.md) · [埋点规范](docs/event-tracking-spec.md) · [标签体系](docs/user-tag-system.md) · [指标口径](docs/metric-definitions.md) · [开发规范](docs/development-guide.md) · [Batch 0 交付报告](docs/batch-0-completion-report.md) · [Batch 1.1 生成设计](docs/batch-1.1/generation-design.md) · [Batch 1.1 数据合同](docs/batch-1.1/generation-data-contract.md) · [Batch 1.1 验证报告](docs/batch-1.1/generation-validation-report.md)
