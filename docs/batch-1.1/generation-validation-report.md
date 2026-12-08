# Batch 1.1 实施与验证报告

日期：2026-12-07 · 结论：**PASS WITH WARNINGS**（核心生成器、clean 数据合同和测试通过；large 未实际生成，详见遗留问题）

## A. 实施摘要

已实现：

- 可复现、种子驱动的合成用户、设备、虚构应用、事件生成器，覆盖 Create → Device → Exposure/Open → Browse/Interact → Register → Active/Retain/Churn 的行为链路。
- 分层活跃度、工作日/周末与日内时段分布、条件注册漏斗、会话内匿名→实名绑定、迟到事件、独立异常注入。
- 注册转化观察：首次 `app_launch` 起 7 天、成熟/未成熟/pending、pending 排除分母。
- 独立数据质量校验器和 CLI 摘要输出；clean 数据零合同错误。
- 86 项测试、Ruff 检查、small/medium 实际生成、固定种子跨进程 digest 比对。

未实现（按任务书禁止/范围限制）：正式事件接收服务、Kafka/Flink/Spark/Paimon、ODS/DWD/DWS/ADS、数据库写入、标签/画像引擎、分群、推荐、增长看板、真实鸿蒙数据、Batch 1.2。large profile 只验证加载，未实际生成。

## B. 文件变更

### 新增

| 文件/目录 | 作用 |
|---|---|
| `configs/generation_small.toml` | 小规模快速 profile |
| `configs/generation_medium.toml` | 本地集成/性能 profile |
| `configs/generation_large.toml` | 规模化 profile（本轮未生成） |
| `configs/generation_anomaly.toml` | 隔离异常测试 profile |
| `src/harmony_intelligence/generation/__init__.py` | 生成器公开 API |
| `.../generation/config.py` | TOML 加载、校验、时间窗口 |
| `.../generation/distributions.py` | 确定性 RNG、UUID/token、时间与抽样 |
| `.../generation/users.py` | 用户计划与 Batch 0 用户投影 |
| `.../generation/devices.py` | 设备目录与归属 |
| `.../generation/applications.py` | 虚构应用目录与分类映射 |
| `.../generation/lifecycle.py` | 活跃日与会话时间 |
| `.../generation/events.py` | 事件 envelope、属性构造与接收时间 |
| `.../generation/behavior_model.py` | 会话、漏斗、身份绑定和行为事件 |
| `.../generation/conversion.py` | 注册状态和成熟转化派生 |
| `.../generation/metadata.py` | 数据集容器、digest、JSONL 写出/读取 |
| `.../generation/validators.py` | 独立质量校验器 |
| `.../generation/generator.py` | 端到端编排与异常注入 |
| `scripts/generate_synthetic_data.py` | 生成 CLI |
| `scripts/inspect_synthetic_data.py` | 检查 CLI |
| `tests/conftest.py` | small 配置/数据集 fixture |
| `tests/unit/test_generation_config.py` | profile 加载与非法配置 |
| `tests/unit/test_users.py` | 用户数量、ID、注册状态、无 PII |
| `tests/unit/test_devices.py` | 设备数量、归属、时间 |
| `tests/unit/test_applications.py` | 应用数量、虚构名称、上线顺序 |
| `tests/unit/test_events.py` | envelope、属性、时间、会话 |
| `tests/unit/test_behavior_model.py` | 分层差异、时段/周末分布 |
| `tests/unit/test_conversion.py` | pending、分母、注册事件一致性 |
| `tests/unit/test_validators.py` | clean 零错误、异常识别、迟到 |
| `tests/unit/test_reproducibility.py` | 同/不同 seed |
| `tests/unit/test_metadata.py` | 元数据与实际记录 |
| `tests/integration/test_generation_pipeline.py` | 写出/回读/digest/文件哈希 |
| `tests/integration/test_generation_profiles.py` | profile 加载与 CLI |
| `tests/integration/test_cross_process_reproducibility.py` | 不同 `PYTHONHASHSEED` 跨进程 |
| `docs/batch-1.1/generation-design.md` | 生成设计 |
| `docs/batch-1.1/generation-data-contract.md` | 与 Batch 0 的字段合同 |
| `docs/batch-1.1/generation-validation-report.md` | 本报告 |

### 修改

| 文件 | 修改 |
|---|---|
| `README.md` | 实施状态、命令、目录、路线图、文档索引 |
| `docs/architecture.md` | 标注 Batch 1.1 生成器与校验器已实现，接收/数仓仍规划 |
| `docs/development-guide.md` | 增加生成器命令、profile 和数据隔离规范 |

### 删除

无。未修改 Batch 0 数据字典、埋点规范、标签体系、指标口径或其他项目。

## C. 数据生成逻辑

- **用户**：活动分层 + 创建日期窗口 + 区域/渠道抽样；注册意图和延迟是计划参数，最终注册状态由事件派生。
- **设备**：每用户 1–N 台，虚构机型/OS/网络；设备归属用于生成和完整性校验，不用作匿名事件回绑。
- **应用**：虚构名称，`app_domain` 提供 8 类多样性，映射到 Batch 0 五类 `app_category`；上线日期早于事件。
- **行为**：逐日活跃抽样 → 每活跃日 1–N 会话 → 会话固定设备/应用 → 首事件 `app_launch` → 注册会话生成注册开始页/提交点击 → 成功注册 → 注册后行为。事件按 `page_view/search/click/favorite/share/purchase` 互斥权重生成，登录/背景为可选事件。
- **时间**：上海业务日；UTC 存储；高峰时段和周末倍率；支持跨午夜会话和窗口右边界截断。
- **迟到**：生成发生时间和接收时间分离；接收时间严格早于业务日结束+72h 为在线，等于或晚于为迟到；不篡改发生时间。
- **异常**：仅在 anomaly profile 注入并标记；clean profile 强制零异常。

完整说明见[生成设计](generation-design.md)。

## D. 数据合同一致性

- 正式事件 envelope 保持 Batch 0 的 11 个客户端键；`event_source/event_version` 映射为 `source/schema_version`，`data_origin` 映射为 `synthetic`。
- 用户保留 `registration_time/registration_channel/region/device_primary_type/account_status/created_at/updated_at/source`，新增 `anonymous_id/registration_status/country_region/acquisition_channel/user_type/conversion_status/data_origin`。
- 设备保留 Batch 0 字段，新增任务书要求的 `user_id/os_family`。
- 应用保留 Batch 0 字段，新增 `launch_date/app_domain/data_origin`；`app_category` 仍为 Batch 0 五类。
- 十类事件属性按 Batch 0 白名单严格生成；`page_view` 使用 `page_id` 表达注册开始，不新增事件类型。
- 会话固定设备/应用/版本；最多一个已知用户；匿名事件不回填；成功注册后同会话身份不变。
- 用户级 7 天注册观察是生成层指标；Batch 0 会话级注册转化仍以成功注册事件和会话资格为准，二者不互相替代。

字段级映射见[生成数据合同](generation-data-contract.md)。

## E. 注册转化逻辑

1. 观察起点为每个用户最早的 `app_launch`，通过用户 `anonymous_id` 与该首会话关联。
2. 观察窗口为 `[first_open, first_open + 7d]`（配置可调）。
3. `converted`：窗口内存在成功 `registration` 事件，事件 `user_id` 已知且与用户记录一致。
4. `not_converted`：观察截止已过窗口且无成功注册。
5. `pending`：`observation_cutoff < first_open + 7d`；不计入成熟分母。
6. 成熟分母 = converted + not_converted；转化率 = converted / 成熟分母，零分母为 `None`。
7. `observation_cutoff` 来自配置，不取生成当天；导出在 `metadata.json` 中记录。
8. 成功注册前必须存在同会话 `page_view(page_id=registration_start)`；成功注册时间严格晚于该页。

small profile 的 5 个 pending 用户已验证不进入分母；medium 本轮无 pending。

## F. 数据质量结果（实际）

### small（`data/generated/small`，seed 20260105）

| 指标 | 实际值 |
|---|---|
| 用户 | 120 |
| 设备 | 183 |
| 应用 | 8 |
| 事件 | 10,153 |
| 注册用户 / 匿名用户 | 41 / 79 |
| converted / not_converted / pending | 41 / 74 / 5 |
| 成熟分母 / 转化率 | 115 / 0.356522 |
| 迟到事件 | 437（实际 4.3041%，配置 4%） |
| 异常事件 | 0（配置 0） |
| total_records | 10,464 |
| valid_records / invalid_records | 10,464 / 0 |
| validation_pass_rate | 1.0 |
| error_counts_by_type | `{}` |
| warning_counts_by_type | `device_without_events=11, late_event=437, pending_sample=5, user_without_identified_events=79` |
| 主键重复 / 非法外键 / 无效时间 / 非 synthetic / 合同不合规 | 0 / 0 / 0 / 0 / 0 |
| dataset_digest | `905a6e13697a2fdb159e0bec253074f904aef928c32082118430b1fc557e979e` |

### medium（`data/generated/medium`，seed 20260301）

| 指标 | 实际值 |
|---|---|
| 用户 / 设备 / 应用 | 600 / 1,182 / 12 |
| 事件 | 172,017 |
| 注册 / 匿名 | 232 / 368 |
| converted / not_converted / pending | 232 / 368 / 0 |
| 成熟分母 / 转化率 | 600 / 0.386667 |
| 迟到事件 | 5,148（实际 2.9927%，配置 3%） |
| total_records / valid / invalid | 173,811 / 173,811 / 0 |
| validation_pass_rate | 1.0 |
| error_counts_by_type | `{}` |
| warning_counts_by_type | `device_without_events=23, late_event=5148, user_without_identified_events=368` |
| dataset_digest | `dfdf8752d50543d5f61a64b1f5a88154eb4603127d44028a89881e52a892590e` |

### anomaly（独立 profile，seed 4242）

| 指标 | 实际值 |
|---|---|
| total_records / valid / invalid | 4,843 / 4,406 / 437 |
| validation_pass_rate | 0.909767 |
| 注入异常事件 | 375（8.0009%，配置 8%） |
| error_counts_by_type | data_origin_invalid=47, duplicate_primary_key=47, event_field_missing=47, event_name_invalid=47, event_properties_invalid=105, foreign_key_missing=47, invalid_time_logic=47, late_event_flag_inconsistent=82, registration_event_inconsistent=95, registration_state_inconsistent=22, session_lifecycle_invalid=170, time_range_violation=14 |

异常 profile 的 `dataset_kind=anomaly_test`，可写入独立输出目录；clean profile 不允许 `invalid_event_ratio > 0`，校验器也会把任何 clean 中的 `is_anomaly` 判为错误。

## G. 测试结果

```text
python -m pytest -q
86 passed in 6.51s
```

- 通过 86，失败 0，跳过 0。
- 覆盖率：未配置 `pytest-cov`，本批未安装新依赖，故不报告覆盖率百分比。
- 测试映射：固定种子可复现（unit + 跨进程 integration）；不同种子；用户/设备/应用数量；主键/外键/事件字段/时间/注册状态/注册成功事件/pending 分母；迟到识别；活跃分层与时间分布；clean 零错误；异常隔离；四 profile 加载；CLI；元数据一致性。

## H. 性能结果

| Profile | 用户 | 应用 | 天数 | 事件 | 生成耗时 | 峰值内存 | 说明 |
|---|---:|---:|---:|---:|---:|---:|---|
| small | 120 | 8 | 28 | 10,153 | 1.399 s | 10,315,991 B（约 9.84 MiB） | 已生成并检查 |
| medium | 600 | 12 | 90 | 172,017 | 25.993 s | 171,229,223 B（约 163.3 MiB） | 已生成并检查 |
| large | 3,000 | 16 | 181 | — | — | — | 仅验证配置加载，未实际生成 |

large 的观测方式：

```text
python scripts/generate_synthetic_data.py --profile large --output data/generated/large
```

CLI 使用 `tracemalloc` 记录 `peak_memory_bytes`，用 `time.perf_counter()` 记录 `elapsed_seconds`，并写入 `metadata.json` 的 `performance`。未执行 large 是为了控制本轮验收的时间、磁盘和内存；不把未执行结果写成实测。

## I. 遗留问题

1. large profile 未实际生成；其内存式批生成在超大用户量下需要分片/流式设计（本批禁止/未实现）。
2. medium 本轮 pending=0，small 有 5 个；两者均由 cohort 时间和 cutoff 决定，规则已测试。
3. `late_event_ratio` 是目标值，最后几天观察空间不足时实际比例略低；元数据记录实际值，不伪造。
4. `anonymous_id` 是会话级生成标注，不是 Batch 0 的跨会话身份键；正式分析不使用它拼接用户。
5. 无 ODS/数据库写入、无正式采集协议；`data/generated/` 仅为测试导出，不称为正式数仓落盘。
6. 无 pytest-cov，未报告覆盖率。
7. 裸 `ruff` 不在原始 PATH；使用 `python -m ruff check .` 和现有用户级 Ruff 子进程完成验收。
8. 应用/OS/机型为虚构目录；`app_domain` 是生成层附加维度，Batch 0 五类 `app_category` 不变。

## J. Git 状态

当前目录**不是 Git 仓库**（`git status` 返回 128）。未初始化、未创建/切换分支、未提交、未推送、未创建远端。生成数据位于 `data/generated/`，按 Batch 0 `.gitignore` 的 `/data/*` 规则不应提交。等待 Batch 1.1 人工验收；未开始 Batch 1.2。
