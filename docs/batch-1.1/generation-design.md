# Batch 1.1 生成器设计

## 1. 范围与边界

本批交付一个**仅生成合成数据（synthetic only）**的可复现行为生成器，为后续采集、清洗、数仓、画像、标签和增长分析提供测试输入。范围包括用户、设备、虚构应用、事件和生成元数据，以及独立质量校验器与 CLI。

本批**不**实现：真实事件接收服务、Kafka/Flink/Spark/Paimon、ODS/DWD/DWS/ADS 作业、数据库写入、标签/画像计算、分群、推荐、增长看板、真实鸿蒙数据或真实业务结论。生成结果可写入被 Git 忽略的 `data/generated/` 临时导出目录，但不构成正式采集或数仓落盘协议。

输入合同以 Batch 0 的[数据字典](../data-dictionary.md)、[埋点规范](../event-tracking-spec.md)、[指标口径](../metric-definitions.md)和[标签体系](../user-tag-system.md)为准。Batch 1.1 新增字段作为生成层元数据，不修改 Batch 0 的正式客户端 envelope；字段映射见[生成数据合同](generation-data-contract.md)。

## 2. 配置与 profile

使用标准库 `tomllib` 读取 TOML，避免引入第三方运行时依赖。配置按 profile 分文件：

| Profile | 用途 | 默认规模 |
|---|---|---|
| `configs/generation_small.toml` | 单元测试、快速冒烟 | 120 用户、8 应用、28 天 |
| `generation_medium.toml` | 本地集成与性能观测 | 600 用户、12 应用、90 天 |
| `generation_large.toml` | 规模化性能观测，不由测试执行 | 3,000 用户、16 应用、181 天 |
| `generation_anomaly.toml` | 校验器异常隔离测试 | 60 用户，独立输出 |

参数包括种子、起止日期、观察截止、用户/应用/设备数量、活动分层、注册概率、注册延迟权重、活跃日概率、每日会话数、会话事件数、事件类型概率、迟到比例、异常比例、区域/渠道权重、时段分布。加载器验证比例和、枚举、时间窗口和迟到所需观察空间；clean profile 强制 `invalid_event_ratio = 0`。

## 3. 生成管线

```text
seed + profile
  → users（分层、创建时间、区域、渠道、注册意图与延迟）
  → devices（每用户 1–N 台，虚构机型/OS/网络）
  → applications（虚构名称、类别、版本、上线日期）
  → behavior model（活跃日 → 会话 → 事件序列 → 身份绑定）
  → device first/last seen
  → registration/conversion derivation
  → metadata + deterministic digest
  → optional isolated anomaly injection (anomaly profile only)
  → JSONL export
```

所有记录带 `source = synthetic` 和 `data_origin = synthetic`。ID 使用种子驱动的确定性合成 token/UUID；不使用真实账号、硬件标识或哈希。

## 4. 用户、设备与应用

- **用户**：以活动分层 `power` / `regular` / `casual` / `dormant` 抽样；创建时间落在模拟窗口前 `creation_window_ratio`，保证至少有一个可用日。区域取 `east/central/west/northeast/unknown`，渠道取 `organic/campaign/referral/other`。注册意图由分层配置概率决定，注册延迟由配置权重抽样，但注册状态最终由实际生成的成功注册事件派生，不直接随机填写。
- **设备**：每个用户 1–`device_count_max` 台，设备类型、虚构机型、`os_family`、`os_version`、网络类别从白名单抽取；一台设备只归属一个合成用户。首末 seen 由事件推导，未被使用的设备用用户创建时刻兜底。
- **应用**：由虚构词根 + 领域后缀生成，含 `productivity/entertainment/shopping/education/finance/travel/health/utility` 的 `app_domain`，映射到 Batch 0 `app_category`（`other/entertainment/shopping/learning/travel`）。每个应用一个版本 `1.0.0`，上线日期早于窗口。

## 5. 行为模型与会话

1. 对用户创建日至窗口结束逐日按分层概率抽样活跃日，周末乘以配置倍率；至少保留一个活跃日。
2. 每个活跃日按分层抽样 1–N 个会话；会话时间偏向配置的早/午/晚高峰，并保留少量夜间活动。
3. 每个会话固定 `device_id`、`app_id`，应用按用户潜在类别偏好加权选择；会话 ID 全局唯一，`anonymous_id` 为会话级生成标注。
4. 会话首事件为 `app_launch`；注册会话在成功注册前先产生 `page_view(page_id=registration_start)` 和 `click(registration_submit)`，再产生 `registration` 成功事件。注册成功事件携带 `user_id`，此后同会话事件才携带该用户；此前匿名事件保持 `user_id = null`。
5. 注册前会话和匿名用户的事件都保持匿名；已注册用户后续会话可产生成功 `login`。购买只在已识别用户、交易型/混合型应用产生，均为成功 CNY 交易。
6. 主要行为按互斥权重从 `page_view/search/click/favorite/share/purchase` 抽取；`click` 只有在同会话、同应用、同一发生身份且搜索严格在此之前 30 分钟内才引用 `search_event_id`。
7. 跨午夜会话按事件自身时间派生 `event_date`，会话可跨业务日；窗口右边界前截断。

## 6. 迟到与异常

- 每个事件生成业务发生时间 `event_timestamp` 和模拟接收时间 `ingestion_timestamp`；接收时间永远不早于发生时间，且不晚于观察截止。
- 线上资格按 Batch 0：`ingestion_timestamp < B(event_date + 1) + 72h` 为 `is_online_eligible=true`，等于截止也算迟到。迟到比例只影响接收时间，不修改业务发生时间。
- `late_event_ratio` 是目标比例；最后几天因观察空间不足，实际比例可能低于配置，元数据记录实际值。
- `invalid_event_ratio` 仅允许在 `dataset_kind=anomaly_test` 使用；异常在独立输出中注入并标记 `is_anomaly=true`、`anomaly_type`，绝不进入 clean profile。

## 7. 可复现性

- 用户、设备、应用、事件、异常各使用由 `SHA-256(seed:stream)` 派生的独立 `random.Random` 流；不依赖 `hash()`、系统时间、进程顺序或 set 迭代顺序。
- 事件/会话/交易 ID 由种子随机流生成；导出前按固定实体顺序计算 `dataset_digest`。
- 同一配置与种子在跨进程、不同 `PYTHONHASHSEED` 下应产生相同 digest 和相同 JSONL 内容。`metadata.json` 的 `generated_at_utc` 是运行时间，不参与数据 digest。
- 不同种子应产生不同 users/events/digest。

## 8. 已知限制

- 大型 profile 只提供配置与观测命令，不在默认测试或本次验收中生成。
- 生成器是内存式批生成；没有流式导出、分片或数据库写入，超大 profile 需后续设计。
- `anonymous_id` 为会话级生成标注，不能用作 Batch 0 的跨会话身份拼接；正式分析仍以事件当时 `user_id` 和 `session_id` 为准。
- 应用目录、设备机型、OS family 均为虚构词表；不代表真实鸿蒙设备或应用。
- 注册转化是生成观察指标；Batch 0 的正式注册转化率仍是会话级口径。两者共享成功注册事件，但不互相替代。
