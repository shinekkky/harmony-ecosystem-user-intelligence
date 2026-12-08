# 数据字典（Batch 0，逻辑设计）

本文定义 PostgreSQL 逻辑模型，不交付建表或计算代码。十种事件及属性字段见 [事件采集规范](event-tracking-spec.md)。表名和字段名为逻辑接口名；`fact_user_event` 和 `fact_user_session` 属 DWD 层。

### 通用约定

- 所有实体血缘均为 `synthetic`：维表来自合成清单或合成事实，事件来自合成生成器，会话、标签、画像由合成输入派生。每张表的 `source` 只允许 `synthetic`。禁止真实 PII，包括姓名、账号、号码、电邮、设备指纹、真实 IP/位置、搜索原词、URL 参数、凭据和支付账户信息；不上生产数据，标识也不得从真实数据派生。隔离记录不得保留可疑 PII 原文。
- `user_id`、`device_id`、`app_id`、`scene_id` 是非空合成 `TEXT` token（允许为空的列除外），匹配区分大小写；拒绝首尾空白，不自动修剪、不限定前缀。`event_id`、`session_id`、`transaction_id` 均为各自全局作用域的合成 UUID。`app_version` 是不含首尾空白的非空合成应用版本文本，与事件 `schema_version` 独立。
- `TIMESTAMPTZ` 为 UTC instant，采集时间须用带显式偏移的 RFC3339；`DATE` 的业务口径为 `Asia/Shanghai`。区间一律左闭右开，`NULL` 上界代表无上界（明确另有限制者除外）。敏感性标为“非敏感合成”或“受限合成”；可关联标识、行为、分类画像和金额虽不是 PII，也限按需访问。JSONB 只允许本文和事件合同约定的结构，不自由透传。

## dim_user

粒度：每个已知合成用户一行。无匿名占位用户。先装载合成用户行，再接收其注册成功事件，不产生 FK 循环依赖。注册列是对账投影，不是另一份注册事实：按当前获准发布输入版本中首条合格成功注册（`event_timestamp`、`event_id` 排序）成对更新；默认线上版本不因人工回补静默变更。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| user_id | TEXT | 否 | PK；非空合成 token | 已知合成用户，不等同于一次注册 | 合成用户清单 | 创建后不改、不复用 | 受限合成 |
| registration_time | TIMESTAMPTZ | 是 | 与 `registration_channel` 同空同非空 | 首次已认定成功注册的 UTC instant；空表示无可用成功事实 | `fact_user_event.event_timestamp` | 以获准发布输入版本重算 | 受限合成 |
| registration_channel | TEXT | 是 | 同时点首条注册属性；`organic`、`campaign`、`referral`、`other`；与 `registration_time` 同空同非空 | 首次成功注册渠道 | `fact_user_event.event_properties.registration_channel` | 与 `registration_time` 原子更新 | 受限合成 |
| region | TEXT | 是 | `east`、`central`、`west`、`northeast`、`unknown` | 合成宏观区域；未声明可空，`unknown` 为声明未知；无真实位置 | 合成用户清单 | 以合成场景显式更新，不用 IP 推断 | 受限合成 |
| device_primary_type | TEXT | 是 | `phone`、`tablet`、`wearable`、`other`；与设备类型值域一致，不是设备 FK | 合成清单声明的主设备类别；空不推断 | 合成用户清单 | 以合成场景显式更新，不按近期事件猜测 | 受限合成 |
| account_status | TEXT | 否 | `active`、`disabled`、`closed` | 合成账号状态，不等于指标活跃状态 | 合成用户清单 | 合成生命周期变化时更新，不删除历史事实 | 受限合成 |
| created_at | TIMESTAMPTZ | 否 | 不晚于 `updated_at` | 仓库用户维度创建 instant，不等于注册 | 合成维度装载时钟 | 创建后不改 | 非敏感合成 |
| updated_at | TIMESTAMPTZ | 否 | 不早于 `created_at` | 仓库用户维度上次实际变更 instant | 合成维度装载/对账时钟 | 随实际变更更新；精确重放不更新 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 用户实体来源 | 合成用户清单及合成事实 | 创建后不改 | 非敏感合成 |

## dim_device

粒度：每台合成设备一行。设备不是人员标识。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| device_id | TEXT | 否 | PK；非空合成 token | 合成设备标识，不含硬件 ID 或指纹 | 合成设备清单 | 创建后不改、不复用 | 受限合成 |
| device_type | TEXT | 否 | `phone`、`tablet`、`wearable`、`other` | 模拟设备大类 | 合成设备清单 | 随该设备初始化 | 非敏感合成 |
| os_version | TEXT | 是 | 非空时为清单允许的合成版本码 | 最近登记的合成系统版本，不是逐事件版本 | 合成设备清单 | 模拟系统升级时更新 | 非敏感合成 |
| device_model | TEXT | 是 | 非空时为白名单合成机型码 | 粗粒度合成设备机型，不是指纹 | 合成设备清单 | 随该设备初始化 | 非敏感合成 |
| network_type | TEXT | 是 | `wifi`、`cellular`、`ethernet`、`offline`、`other` | 最近登记的模拟网络类别；不是逐事件连接记录 | 合成设备清单 | 随模拟网络更新，不用 IP 推断 | 非敏感合成 |
| first_seen_at | TIMESTAMPTZ | 是 | 与 `last_seen_at` 同空同非空，非空时不晚于 `last_seen_at` | 最早合法 DWD 事件的 instant；尚无事件则空 | `fact_user_event.event_timestamp` | 更早有效事件入库时更新 | 受限合成 |
| last_seen_at | TIMESTAMPTZ | 是 | 与 `first_seen_at` 同空同非空，非空时不早于 `first_seen_at` | 最近合法 DWD 事件的 instant；尚无事件则空 | `fact_user_event.event_timestamp` | 更晚有效事件入库时更新 | 受限合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 设备实体来源 | 合成设备清单及合成事实 | 创建后不改 | 非敏感合成 |

## dim_application

粒度：每个应用版本一行；采用自然主键 `(app_id, app_version)`，`app_id` 本身不唯一，不引入 surrogate key。事件和会话分别引用应用版本。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| app_id | TEXT | 否 | 复合 PK `(app_id, app_version)`；非空合成 token | 合成应用标识 | 合成应用版本清单 | 创建后不改 | 非敏感合成 |
| app_name | TEXT | 否 | 非空且来自清单，不接收任意自由文本 | 合成应用显示名 | 合成应用版本清单 | 该版本初始化后固定 | 非敏感合成 |
| app_category | TEXT | 否 | `travel`、`shopping`、`learning`、`entertainment`、`other` | 应用类别；可参与场景映射 | 合成应用版本清单 | 该版本初始化后固定 | 非敏感合成 |
| app_version | TEXT | 否 | 复合 PK `(app_id, app_version)`；非空 | 合成应用版本 | 合成应用版本清单 | 新版本新增维度行 | 非敏感合成 |
| service_type | TEXT | 是 | `content`、`transactional`、`mixed`、`other` | 应用服务形态，不等于事件的 `service_category` | 合成应用版本清单 | 该版本初始化后固定 | 非敏感合成 |
| created_at | TIMESTAMPTZ | 否 | 仓库 UTC instant | 应用版本维度行装载时间 | 合成维度装载时钟 | 创建后不改 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 应用版本实体来源 | 合成应用版本清单 | 创建后不改 | 非敏感合成 |

## dim_scene

补充维度，粒度为每个应用版本的一个合成场景。场景是可选事件上下文，不充当匿名身份或兴趣归类键。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| app_id | TEXT | 否 | 复合 PK 成员；与 `app_version` 组成 FK → `dim_application` | 场景所属应用 | 合成场景清单 | 创建后不改 | 非敏感合成 |
| app_version | TEXT | 否 | 复合 PK 成员；与 `app_id` 组成 FK → `dim_application` | 场景所属应用版本 | 合成场景清单 | 版本变化时新增行 | 非敏感合成 |
| scene_id | TEXT | 否 | PK `(app_id, app_version, scene_id)` 的第三列；非空合成 token | 该应用版本下的合成场景 | 合成场景清单 | 创建后不改 | 非敏感合成 |
| scene_category | TEXT | 否 | 合成清单枚举 `entry`、`detail`、`other` | 模拟场景类型，与兴趣场景分类独立 | 合成场景清单 | 创建后不改 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 场景实体来源 | 合成场景清单 | 创建后不改 | 非敏感合成 |

## fact_user_event

粒度：每个合法且主体、作用域校验通过的唯一事件一行；包括合法匿名和超期事实。全局 `event_id` 先对规范客户端内容做幂等，排除接收时间及一切派生字段；冲突隔离、不覆盖首条。父维度待到齐可先进入待校验，确认未知或作用域冲突则不进 DWD。无有效搜索引用影响点击归因，不删除合法点击。属性的类型、可空、含义及来源见 [十种事件属性合同](event-tracking-spec.md#十种事件属性合同100)。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| event_id | UUID | 否 | 全局 PK；不按日、事件名或应用划分唯一性 | 合成事件标识和幂等键 | 合成事件 envelope | 首条入库后不改 | 受限合成 |
| event_name | TEXT | 否 | 十种白名单 | 事件种类，决定属性合同 | 合成事件 envelope | 首条入库后不改 | 非敏感合成 |
| user_id | TEXT | 是 | FK → `dim_user(user_id)`；成功注册/登录必填 | 发生时身份；空为匿名，不用会话反填 | 合成事件 envelope | 保留原值 | 受限合成 |
| device_id | TEXT | 否 | FK → `dim_device(device_id)`；复合会话 FK 成员 | 事件所在设备 | 合成事件 envelope | 首条入库后不改 | 受限合成 |
| app_id | TEXT | 否 | 应用版本/会话/可选场景复合 FK 成员 | 事件所在应用 | 合成事件 envelope | 首条入库后不改 | 非敏感合成 |
| session_id | UUID | 否 | FK `(session_id, device_id, app_id)` → `fact_user_session` 同名列 | 事件所属全局合成会话 | 合成事件 envelope | 首条入库后不改 | 受限合成 |
| event_timestamp | TIMESTAMPTZ | 否 | 从带显式偏移的 RFC3339 归一 | 事件发生 instant | 合成事件 envelope | 归一后不改 | 受限合成 |
| event_date | DATE | 否 | `(event_timestamp AT TIME ZONE 'Asia/Shanghai')::date` | 事件所属业务日 | `event_timestamp` 派生 | 派生后不改 | 受限合成 |
| scene_id | TEXT | 是 | FK `(app_id, app_version, scene_id)` → `dim_scene`，`MATCH SIMPLE`；应用版本 FK 始终生效 | 该应用版本中的可选场景 | 合成事件 envelope | 首条入库后不改 | 非敏感合成 |
| event_properties | JSONB | 否 | 顶层对象；按 `(event_name, schema_version)` 验证白名单 | 事件专用属性，不透传任意扩展字段 | 合成事件 envelope 和属性校验器 | 归一后不改 | 受限合成 |
| ingestion_timestamp | TIMESTAMPTZ | 否 | 不接收客户端入参；保留首条规范记录的 UTC 接收 instant | 迟到判断基准；待校验、重放不重置 | 接收管道时钟 | 初次接收后不改 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 事件血缘 | 合成事件 envelope | 首条入库后不改 | 非敏感合成 |
| schema_version | TEXT | 否 | 本批属性合同 `1.0.0` | 事件协议版本，不是应用版本 | 合成事件 envelope | 首条入库后不改 | 非敏感合成 |
| app_version | TEXT | 否 | FK `(app_id, app_version)` → `dim_application` | 事件本身的应用版本 | 合成事件 envelope | 首条入库后不改 | 非敏感合成 |
| is_online_eligible | BOOLEAN | 否 | 首次接收 **严格早于** `event_date` 结束 instant 加 72 小时为真；等于截止也超期 | 线上时效门槛；并不保证符合指标专用条件 | `event_date`、`ingestion_timestamp` 派生 | 派生后不改；人工回补不翻转 | 非敏感合成 |

## fact_user_session

粒度：全局唯一 `session_id` 一行；固定设备和 `app_id`，最多绑定一个已知用户。不支持共享身份或换绑；匿名转实名不重写匿名事件。同一 `app_id` 可以跨版本，会话版本取 `(event_timestamp, event_id)` 排序首事件的版本。首次有效事件原子创建会话、校验一致性并入库，后续事件更新；批量或并发写入也须保证相同约束。全量会话含超期合法事实；线上会话必须用合格事件重新派生，不借全量 `user_id` 或首尾来补线上历史。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| session_id | UUID | 否 | PK；另设 UNIQUE `(session_id, device_id, app_id)` 供事件复合 FK | 全局合成会话，亦是稳定匿名会话 | 合成事件 `session_id` | 创建后不改、不复用 | 受限合成 |
| user_id | TEXT | 是 | FK → `dim_user(user_id)`；仅一次 `NULL` → 已知用户 | 唯一已绑定用户；空表示未绑定 | 首个带合法非空用户并通过写入的事件 | 只晚绑定一次；不回写匿名事实 | 受限合成 |
| device_id | TEXT | 否 | FK → `dim_device(device_id)`；复合 UNIQUE 成员 | 整个会话所属设备 | 合成事件 `device_id` | 初次有效写入后固定 | 受限合成 |
| app_id | TEXT | 否 | 复合 UNIQUE 成员；与 `app_version` 组成 FK → `dim_application` | 整个会话所属应用 | 合成事件 `app_id` | 初次有效写入后固定 | 非敏感合成 |
| session_start | TIMESTAMPTZ | 否 | 不晚于 `session_end` | 最早有效事件 instant，不必为启动事件 | `fact_user_event.event_timestamp` | 更早事件入库时更新 | 受限合成 |
| session_end | TIMESTAMPTZ | 否 | 不早于 `session_start` | 最后观测有效事件 instant，不表示会话已关闭 | `fact_user_event.event_timestamp` | 更晚事件入库时更新 | 受限合成 |
| duration_seconds | BIGINT | 否 | 非负；`floor(extract(epoch from (session_end - session_start)))` | 首末观测时长，整数秒；单事件为 0，不等于前台时长 | `session_start`、`session_end` 派生 | 随首尾重算 | 受限合成 |
| event_count | BIGINT | 否 | 正整数；按该会话的唯一 DWD 事件计数 | 合法事件数，非活动事件也计入 | `fact_user_event` 派生 | 唯一合法事件入库时更新，重放不变 | 受限合成 |
| app_version | TEXT | 否 | 与 `app_id` 组成 FK → `dim_application` | 全量会话首事件的版本 | 首事件 `app_version` | 首事件变化时重算 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 合成会话血缘 | `fact_user_event.source` | 创建后不改 | 非敏感合成 |

## user_tag

粒度：每个标签定义版本一行；同 `tag_id` 各版本有效期不重叠。口径、算法、值域、基数或调度更改须发新版本，不能就地改写历史规则。跨行及跨表约束由发布校验、原子写入或等效数据库约束落实，不依赖普通行级 `CHECK` 跨表读取。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tag_id | TEXT | 否 | 复合 PK `(tag_id, version)`；非空合成代码 | 标签逻辑标识 | 合成标签目录 | 跨版本稳定 | 非敏感合成 |
| tag_name | TEXT | 否 | 非空；非键 | 标签可读名称 | 合成标签目录 | 版本发布后不改 | 非敏感合成 |
| tag_category | TEXT | 否 | 合成标签目录受控枚举 | 标签归属类目（如属性、行为、兴趣） | 合成标签目录 | 版本发布后不改 | 非敏感合成 |
| tag_type | TEXT | 否 | `numeric`、`categorical`、`boolean` | 值的 JSONB 标量类型 | 合成标签目录 | 改类型须升版 | 非敏感合成 |
| description | TEXT | 否 | 非空；不含个人输入 | 面向业务的标签定义及适用条件 | 合成标签目录 | 语义变化须升版 | 非敏感合成 |
| calculation_rule | TEXT | 否 | 非空；版本化规则引用或声明 | 输入、窗口、计算、缺失处理及冲突优先级 | 合成标签目录 | 改规则须升版 | 非敏感合成 |
| update_frequency | TEXT | 否 | 合成调度枚举；本批每日 `daily` | 设计计算频率，日批 D+1 03:30（上海）开始 | 合成标签目录 | 改频率须升版 | 非敏感合成 |
| version | INTEGER | 否 | 复合 PK `(tag_id, version)`；从 1 开始递增 | 标签定义版本 | 合成标签目录 | 新版本新增行 | 非敏感合成 |
| is_active | BOOLEAN | 否 | 定义当前是否开放使用；不替代指定时点的区间判定 | 当前规则目录状态 | 合成标签发布流程 | 发布或退役时更新，不据此删除历史 | 非敏感合成 |
| is_multi_value | BOOLEAN | 否 | `false` 单值；`true` 多值分行 | 同标签结果集合基数 | 合成标签目录 | 改基数须升版 | 非敏感合成 |
| value_domain | JSONB | 否 | 类别为 `allowed_values` 非空不重复字符串数组；数值为可选 `min`、`max` 数字对象（下界不大于上界）；布尔为空对象 | 允许的值域，数值端点含在范围内，无界则略去键 | 合成标签目录 | 改值域须升版 | 非敏感合成 |
| effective_from | TIMESTAMPTZ | 否 | 含端点，同 `tag_id` 的定义有效期不重叠 | 版本开始生效 instant | 合成标签发布计划 | 发布后不改 | 非敏感合成 |
| effective_to | TIMESTAMPTZ | 是 | 不含端点；非空时大于 `effective_from` | 版本结束 instant | 合成标签发布计划 | 退役或切版时关区间 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 标签定义血缘 | 合成标签目录 | 创建后不改 | 非敏感合成 |

## user_tag_value

粒度：已识别用户在某定义版本、某有效区间内的一个标签值。集合按 `(user_id, tag_id, tag_version, effective_from)` 分组；同组共用上界和计算时间，原子发布。不同集合对同用户同标签不得重叠（含跨版本），且完全落在定义有效区间内。多值分行、不用数组占位；无可用结果则不写。线上标签在 D+1 上海 06:00 锚点生效，TTL 24 小时，定义退役可提前失效；未刷新不延长旧值。计算批次、冻结输入与发布/回补审批的对账拟由独立发布清单记录，不新增本批核心物理表。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| user_id | TEXT | 否 | 复合 PK 成员；FK → `dim_user(user_id)` | 标签对应的已识别合成用户 | 合成用户维度及已识别事实 | 行发布后不改 | 受限合成 |
| tag_id | TEXT | 否 | 复合 PK 成员；与 `tag_version` 组成 FK → `user_tag(tag_id, version)` | 使用的逻辑标签 | 合成标签规则目录 | 行发布后不改 | 非敏感合成 |
| tag_value | JSONB | 否 | 复合 PK 成员；类型必须匹配定义，数值为 JSON 数字、类别为 JSON 字符串、布尔为 JSON `true`/`false`；符合值域；禁止 JSON null、数组、对象 | 单个标签值，如 `12.5`、`"frequent"` 或 `true` | 合成标签计算 | 变化写入新集合，不修改旧值 | 受限合成 |
| confidence | NUMERIC(5,4) | 是 | 非空时在 0–1；规则未定义置信度则空 | 计算置信度，不以 0 代替缺失 | 合成规则计算 | 值随该结果行固定 | 受限合成 |
| calculated_at | TIMESTAMPTZ | 否 | 同组一致 | 实际计算 instant，不等于生效时间 | 合成标签作业时钟 | 发布后不改 | 非敏感合成 |
| effective_from | TIMESTAMPTZ | 否 | 复合 PK 成员；含端点；位于定义有效期内 | 结果集合开始生效 instant | 合成发布规则 | 新集合写入新起点 | 受限合成 |
| effective_to | TIMESTAMPTZ | 否 | 不含端点；大于起点且不晚于 `effective_from + 24h` 或定义上界 | 结果集合停止生效 instant | TTL 与定义发布计划 | 如退役须同集合原子关区间 | 受限合成 |
| tag_version | INTEGER | 否 | PK `(user_id, tag_id, tag_version, effective_from, tag_value)`；与 `tag_id` 组成上述 FK | 使用的定义版本；PK 按 JSONB 标量值去重 | 合成标签规则目录 | 随新规则写新集合 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 标签结果血缘 | 合成计算管道 | 创建后不改 | 非敏感合成 |

单值标签同组恰一行；多值同组每个不同值一行。发布或关闭定义版本时同步验证结果区间。JSONB 数值按数值相等去重（如 `1` 和 `1.0`）；类别按精确字符串比较，不将数字字符串转换成数值类型。

## user_profile_snapshot

粒度：每个已识别用户、数据日 D、画像发布版本一行。数据日按上海日历；行为计算只取业务时间截至 D 的已识别合格事实，标签在 D+1 上海 06:00 的固定时点取有效结果（初始计划 D+1 03:30 开始计算）。画像发布后不可变；窗口内补到数据通过升版，不覆盖已有版本，人工回补须批准并显式选用其发布版本。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| user_id | TEXT | 否 | 复合 PK 成员；FK → `dim_user(user_id)` | 画像所属的已识别合成用户 | 合成用户维度及已识别事实 | 发布后不改 | 受限合成 |
| snapshot_date | DATE | 否 | 复合 PK 成员；上海业务日 | 画像所描述的数据日 D，不是运行或发布时间 | 合成快照计算参数 | 发布后不改 | 受限合成 |
| activity_level | TEXT | 是 | 与获准的 `active_level` 定义版本值域一致 | 在标签锚点有效的活跃度类别，缺失不猜测 | `active_level` 标签结果 | 重算仅发新画像版本 | 受限合成 |
| lifecycle_stage | TEXT | 是 | 从同一发布修订中五个生命周期布尔结果的唯一 `true` 映射为状态代码；缺失或不唯一则空 | 在标签锚点有效的生命周期阶段，不额外定义一个类别标签 | [标签体系](user-tag-system.md) 的生命周期结果组 | 重算仅发新画像版本 | 受限合成 |
| interest_category | JSONB | 否 | `scene_map_v1` 场景值域内的去重字符串数组；完整输入无可用兴趣为 `[]`，输入缺失另记发布审计；标签结果仍分行 | 在标签锚点从获准兴趣标签结果按 `scene_map_v1` 投影的场景集合 | 有效的合成标签结果及版本化映射 | 重算仅发新画像版本 | 受限合成 |
| behavior_summary | JSONB | 否 | 受控对象：`active_days_30d` 0–30 整数、`revenue_cny_30d` 非负十进制数，两字段必填；覆盖缺失不得填 0 或发布为已完备画像 | 截至 D（含 D）的最近 30 个业务日活跃天数及 CNY 成功去重收入；覆盖完整且无符合事实时才为 0 | 合格且已识别的 `fact_user_event`，按指标口径计算 | 重算仅发新画像版本；缺覆盖记发布审计 | 受限合成 |
| profile_version | INTEGER | 否 | PK `(user_id, snapshot_date, profile_version)`；同用户日从 1 递增 | 发布版本，读最新须显式选择 | 合成快照发布计划 | 增版新增行，旧版保留 | 非敏感合成 |
| tag_as_of_timestamp | TIMESTAMPTZ | 否 | `snapshot_date` 加一日的 `Asia/Shanghai` 06:00 转 UTC | 冻结标签的固定取值时点，不是数据日结束或生成时间 | `snapshot_date` 派生 | 发布后不改 | 非敏感合成 |
| updated_at | TIMESTAMPTZ | 否 | 仓库 UTC instant | 该画像版本实际发布时间 | 合成快照发布时钟 | 该版本发布后不改 | 非敏感合成 |
| source | TEXT | 否 | CHECK = `synthetic` | 画像快照血缘 | 合成快照计算管道 | 创建后不改 | 非敏感合成 |

标签到画像的投影必须校验规则版本及有效期；冻结输入和标签定义版本在发布清单对账，不用当前状态回填历史。标签、画像、A/B、LTV 与各项聚合仅为设计，本批不执行计算。
