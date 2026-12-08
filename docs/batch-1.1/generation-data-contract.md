# Batch 1.1 生成数据合同

本文件说明生成数据集如何与 Batch 0 合同对齐。**Batch 0 仍是正式事件 envelope 和维度字段的权威来源**；本批只增加生成层元数据，不删除、不改名 Batch 0 已有字段，也不改变 `schema_version=1.0.0`。

## 1. 通用标识

| 概念 | 生成值 |
|---|---|
| 数据来源 | `source = synthetic`，`data_origin = synthetic` |
| 用户 | `usr_` + 12 位十六进制合成 token，全局唯一 |
| 匿名身份 | `anon_` + 会话 UUID 去连字符；会话级，不跨会话拼接 |
| 设备 | `dev_` + 12 位十六进制合成 token |
| 应用 | `app_` + 10 位十六进制合成 token |
| 事件/会话/交易 | 由种子驱动的 UUID 文本 |

`event_id`、`session_id` 全局唯一；`transaction_id` 为合成 UUID。用户、设备、应用 token 不含真实身份、硬件指纹或真实品牌。

## 2. 用户记录

| 生成字段 | Batch 0 对应 | 说明 |
|---|---|---|
| `user_id` | `dim_user.user_id` | 已知合成用户；匿名阶段也保留主用户行 |
| `anonymous_id` | 无（生成层新增） | 首个会话的会话级匿名标注；不得用于跨会话身份拼接 |
| `created_at` | `dim_user.created_at` | 用户创建时刻；所有事件不早于该时刻 |
| `registration_status` | 无（生成层新增） | `registered` / `anonymous`，由成功注册事件派生 |
| `registration_time` | `dim_user.registration_time` | 首条成功注册事件时间；未注册为空 |
| `registration_channel` | `dim_user.registration_channel` | `organic/campaign/referral/other`，与成功注册事件一致 |
| `country_region` | `dim_user.region`（别名） | 取 `east/central/west/northeast/unknown` |
| `region` | `dim_user.region` | 与 `country_region` 相同，保留 Batch 0 字段名 |
| `acquisition_channel` | `dim_user.registration_channel`（获取渠道） | 与注册渠道同值，作为获取来源 |
| `user_type` | 无（生成层新增） | `power/regular/casual/dormant` 活动分层 |
| `device_primary_type` | `dim_user.device_primary_type` | 首个设备类型 |
| `account_status` | `dim_user.account_status` | 合成账号状态，固定 `active` |
| `conversion_status` | 无（生成层新增） | `converted/not_converted/pending/not_observed`，见第 6 节 |
| `updated_at` | `dim_user.updated_at` | 不早于 `created_at`；成功注册时更新到注册时刻 |
| `source` / `data_origin` | `dim_user.source` | 均为 `synthetic` |

## 3. 设备记录

| 生成字段 | Batch 0 对应 | 说明 |
|---|---|---|
| `device_id` | `dim_device.device_id` | 全局唯一合成 token |
| `user_id` | 生成层新增（Task 2.2） | 设备归属的合成用户；**仅用于生成与完整性校验，不用于把匿名事件回绑用户** |
| `device_type` | `dim_device.device_type` | `phone/tablet/wearable/other` |
| `os_family` | 生成层新增 | `aurora_os/nimbus_os/lumen_os`，虚构 OS 家族 |
| `os_version` | `dim_device.os_version` | 虚构版本码 |
| `device_model` | `dim_device.device_model` | 白名单虚构机型 |
| `network_type` | `dim_device.network_type` | `wifi/cellular/ethernet/offline/other` |
| `first_seen_at` / `last_seen_at` | `dim_device.first_seen_at/last_seen_at` | 由事件推导；未使用设备回落到用户创建时刻 |
| `source` / `data_origin` | `dim_device.source` | 均为 `synthetic` |

## 4. 应用记录

| 生成字段 | Batch 0 对应 | 说明 |
|---|---|---|
| `app_id` | `dim_application.app_id` | 全局唯一；本批每个 app 一个版本 |
| `app_name` | `dim_application.app_name` | 虚构词根 + 领域后缀，不使用真实品牌 |
| `app_category` | `dim_application.app_category` | `travel/shopping/learning/entertainment/other` |
| `app_domain` | 生成层新增 | `productivity/entertainment/shopping/education/finance/travel/health/utility`，提供 Batch 0 五类之外的领域多样性 |
| `app_version` | `dim_application.app_version` | 本批固定 `1.0.0` |
| `service_type` | `dim_application.service_type` | `content/transactional/mixed/other` |
| `launch_date` | 生成层新增（Task 2.3） | 应用上线日期，早于窗口内事件 |
| `created_at` | `dim_application.created_at` | 维度装载时刻，早于窗口 |
| `source` / `data_origin` | `dim_application.source` | 均为 `synthetic` |

类别映射：`productivity → other`、`entertainment → entertainment`、`shopping → shopping`、`education → learning`、`finance → other`、`travel → travel`、`health → other`、`utility → other`。

## 5. 事件记录

### 5.1 正式 envelope 投影

以下 11 个键构成 Batch 0 客户端 envelope，可直接交给 `harmony_intelligence.common.event_schema.validate_event_envelope`：

```text
event_id, event_name, user_id, device_id, app_id, app_version,
session_id, event_timestamp, event_properties, schema_version, source
```

`scene_id` 本批不生成。`event_properties` 按 Batch 0 十类事件白名单严格构造，无自由文本或额外字段。`event_timestamp` 使用带显式偏移的 RFC3339；`event_date` 由上海业务日派生。

### 5.2 生成层附加列（不属于客户端 envelope）

| 生成字段 | 作用 |
|---|---|
| `anonymous_id` | 会话级匿名标注；不进入 envelope |
| `event_date` | 上海业务日派生；由仓库计算 |
| `ingestion_timestamp` | 模拟接收时刻；由接收管道赋值，客户端不发送 |
| `is_online_eligible` | `ingestion_timestamp < B(event_date+1)+72h`；严格早于截止 |
| `is_late` | `not is_online_eligible` |
| `data_origin` | 固定 `synthetic` |
| `is_anomaly` / `anomaly_type` | 仅异常测试输出为 true/类型；clean 恒为 false/null |

Batch 1.1 任务书中的 `event_source` / `event_version` 在本项目分别映射为 Batch 0 的 `source` / `schema_version`；`data_origin` 与 `source=synthetic` 同义。这样避免在同一事件中出现两套版本/来源字段。

### 5.3 事件语义与属性

| 业务语义 | 生成事件 | 关键属性 |
|---|---|---|
| 应用曝光/发现 | 首次 `app_launch` | `launch_type` |
| 应用打开 | `app_launch` | `launch_type` |
| 页面浏览 | `page_view` | `page_id`、可空内容/服务分类 |
| 功能使用 | `click`/`favorite`/`share` | 目标 token、可空分类；点击可引用搜索 |
| 搜索 | `search` | `keyword_category/result_count/search_source` |
| 注册开始 | `page_view(page_id=registration_start)` + `click(target_id=registration_submit)` | 不冒充注册成功 |
| 注册成功 | `registration` | `registration_status=success`，`user_id` 必填 |
| 关键功能完成 | `purchase` | 成功 CNY、交易 UUID、金额、商品/服务分类 |
| 会话开始 | 会话首事件 `app_launch` | 会话 ID、设备、应用 |
| 会话结束 | `app_background` 或最后观测事件 | 不表示会话必然关闭 |

Batch 0 没有独立的 exposure/registration_start/session_end 事件名，因此不新增事件类型；用现有事件和 `page_id/target_id/会话派生` 表达。

### 5.4 会话规则

- 同一 `session_id` 固定 `device_id`、`app_id` 和 `app_version`；不跨设备/应用。
- 一个会话最多绑定一个已知用户；成功注册后同会话的非空 `user_id` 不再改变。
- 匿名事件保留 `user_id=null`；不从会话、设备或后续注册回填历史匿名事件。
- 会话首事件为 `app_launch`；`session_start/session_end` 可由事件首末推导，`session_end` 是最后观测事件，不是排他关闭时刻。

## 6. 注册转化观察

- 观察起点：用户首个 `app_launch`（通过 `anonymous_id` 与首个会话关联）。
- 观察窗口：`[first_open, first_open + registration_window_days]`，默认 7 天；配置可调。
- `converted`：窗口内存在成功注册事件（`registration_status=success`，事件 `user_id` 已知）。
- `not_converted`：观察窗口已结束且未注册。
- `pending`：`observation_cutoff < first_open + window`，窗口尚未成熟；**不计入成熟转化率分母**。
- `not_observed`：无首个 app_launch；本生成器默认不产生，保留为完整性状态。
- 成熟分母 = `converted + not_converted`；`conversion_rate = converted / mature_denominator`，零分母为 `None`。
- 观察截止由配置显式给出，不取“生成当天”；`metadata.observation_cutoff` 与数据集一并导出。
- 该用户级注册观察是 Batch 1.1 的合成观察指标；Batch 0 正式注册转化率仍是会话级指标。二者共享同一批成功注册事件和“注册开始早于成功”的约束，不相互替代。

## 7. 校验与隔离

独立校验器检查主键、外键、时间逻辑、注册状态、设备关联、事件字段、事件名、属性合同、会话生命周期、注册事件、时间范围、`synthetic` 标记、配置数量、迟到标记、转化状态和 digest。默认 clean 数据必须零合同错误；异常测试数据只在 `dataset_kind=anomaly_test` 的独立 profile/输出中产生，并带 `is_anomaly=true`，不得混入 clean。
