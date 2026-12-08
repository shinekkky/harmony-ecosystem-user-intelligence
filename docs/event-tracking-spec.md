# 事件采集规范（Batch 0，逻辑设计）

本规范定义合成事件入参、属性校验及业务使用边界，不交付 SDK、处理作业、实验或计算结果。仓库字段、关系及保留版本见 [数据字典](data-dictionary.md)，聚合与指标窗口以 [指标口径](metric-definitions.md) 为准。

## 来源、主体与隐私边界

- 合成生成器使用已登记的合成用户、设备、应用版本和场景清单。处理器只接受 `source=synthetic`，派生会话、标签、画像同样标记 `synthetic`；不从真实账号或硬件标识哈希生成 token。合成值接入生产来源、设置 `source=synthetic` 都不会使其合规。
- 不接收 PII 或自由输入：不采集姓名、账号、号码、电邮、设备指纹、IP、精确地理位置、原始搜索词、页面 URL/查询参数、分享对象、支付账号、凭据或任意附加 JSON。白名单 token 必须来自合成清单；隔离元数据不得保留可疑 PII 原文。
- 匿名事件必须提交稳定、合成且全局唯一的 `session_id`（UUID）和 `user_id: null`。匿名识别止于该会话，不用设备拼人，也不串联匿名会话。会话固定同一 `device_id` 与 `app_id`；应用版本可变，每条事件记录自己的 `app_version`，会话记首事件版本。已知用户可以晚绑定一次，旧匿名事件留空；冲突用户、换设备或换应用必须另起会话。未带身份的事件不从会话回填。一方绑定后，在本会话内的非空身份只能是该用户；注册和登录失败可以不带用户，若带则必须已知且无会话身份冲突。
- 应用维度自然主键 `(app_id, app_version)`；事件和会话均携版本并分别引用维度。`scene_id` 存在时须归属事件的应用版本。不接受未知设备、应用版本、非空用户或非空场景；可先等待维度补齐，确认未知或关系冲突时隔离。合法匿名不是未知用户。

## 事件 envelope

JSON 顶层对象，只允许下表列出的客户端键。客户端不发送 `ingestion_timestamp`、`event_date`、`is_online_eligible`；这些是仓库字段。`user_id` 键必传但允许 `null`，`scene_id` 可省略或传 `null`，其他客户端键必传且非空。文本 token 和版本不得有首尾空白，不限定合成 token 前缀；UUID 用带连字符的文本，入库规范化为小写表示。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| event_id | UUID 文本 | 否 | 全局幂等键；DWD PK | 一次事件的全局稳定标识，重传复用 | 合成生成器 | 首次生成后不改 | 受限合成 |
| event_name | TEXT | 否 | 十种事件白名单 | 事件类别 | 合成生成器 | 首次生成后不改 | 非敏感合成 |
| user_id | TEXT | 是 | 键必传；非空时为已知合成 token；DWD FK → `dim_user` | 发生时已识别身份，不可用匿名占位 token | 合成事件主体 | 不回填、不重写 | 受限合成 |
| device_id | TEXT | 否 | 非空合成 token；DWD FK → `dim_device` 并受会话作用域约束 | 事件所属设备 | 合成设备清单 | 事件固定；换设备开新会话 | 受限合成 |
| app_id | TEXT | 否 | 非空合成 token；应用版本 FK 和复合会话 FK 成员 | 事件所属应用 | 合成应用清单 | 事件固定；换应用开新会话 | 非敏感合成 |
| session_id | UUID 文本 | 否 | 全局会话标识；DWD 以 `(session_id, device_id, app_id)` 引用会话 | 合成会话标识，匿名也不缺省 | 合成生成器 | 同会话固定，不跨设备、应用或身份换绑 | 受限合成 |
| event_timestamp | RFC3339 文本 | 否 | `YYYY-MM-DDTHH:MM:SS[.1–6位](Z 或 ±HH:MM)`；有效日期时间，拒绝 `-00:00` 和闰秒 | 事件发生时间；仓库转 UTC `TIMESTAMPTZ` | 合成事件时钟 | 归一后不改 | 受限合成 |
| event_properties | JSON 对象 | 否 | 基础 Schema 只验对象；属性校验器按 `(event_name, schema_version)` 选白名单 | 事件类别专用业务属性 | 合成事件生成器 | 归一后不改 | 受限合成 |
| schema_version | TEXT | 否 | 本批合同 `1.0.0`；基础 envelope 的形状校验不负责属性版本 | 事件协议版本，不是 `app_version` | 合成生成器 | 首次生成后不改 | 非敏感合成 |
| source | TEXT | 否 | 仅 `synthetic` | 事件血缘 | 合成生成器 | 首次生成后不改 | 非敏感合成 |
| app_version | TEXT | 否 | 合成非空文本，与 `app_id` 组成 DWD FK → `dim_application` | 事件发生的应用版本 | 合成应用版本清单 | 事件固定，后续事件可变 | 非敏感合成 |
| scene_id | TEXT | 是 | 键可省略；非空为合成 token；DWD 复合 FK → `dim_scene` | 当前应用版本中的可选场景 | 合成场景清单 | 事件固定 | 非敏感合成 |

### 处理顺序、重放和迟到

1. 管道在接收时赋 UTC `ingestion_timestamp`，但**不得**把它放进事件内容比较。先验证 JSON/no PII、envelope 形状和版本对应属性白名单，再归一事件内容：UUID 按 UUID 值、时间按 UTC instant、对象键序无关、数字按精确十进制值、可省略可空字段缺省等于 JSON `null`；标识与枚举字符串按原值区分大小写，不做自动修剪。拒绝重复 JSON 键，避免不同解析器产生不同结果。比较包括客户端所有规范字段（含事件、应用版本和 `source`），不包括 `ingestion_timestamp`、`event_date` 或任何派生字段；哈希只能加速，须可确认规范内容本身相等。
2. 对同一全局 `event_id` 原子地保留首条通过内容校验的规范事件和接收 instant，包括暂待维度的事件。相等即精确重放：不新增、不重置接收时间，待校验事件可重试自身校验；不等即冲突隔离，原记录、会话和聚合不覆盖。形状/属性/PII 不合格的载荷不占规范 ID。首条若最终被判断未知主体或作用域冲突，则不进 DWD；不同内容不能用同一个 ID 替换首条。受控纠正由源端发新 ID 并留下审计关系，不由重试覆盖。
3. 完成维度/会话作用域校验后，合法事件（含匿名）允许留在 `fact_user_event`（DWD）。`event_date` 为事件时间转 `Asia/Shanghai` 的日历日；某业务日的结束 instant 是下一业务日上海 `00:00` 对应的 UTC instant。首条接收 **严格早于** 此 instant 加 72 小时才在线上时效范围；恰到或晚于截止均归人工回补。例：上海业务日 `2026-01-01` 的截止为 `2026-01-04T16:00:00Z`（上海 `2026-01-05T00:00:00+08:00`）。接收时间早于截止、因补齐维度延迟落库的事件仍按原接收时间分类；若相关线上分区已发布封账，须走审批重发版本，不静默改数。主体冲突的待校验条目不写 DWD。
4. 超期且合法的事实仍留 DWD、进入人工回补队列，不静默写入线上聚合。回补显式记录业务日/规则版本、影响指标和审批，生成独立版本并延续输入血缘；不翻转 `is_online_eligible`、不覆盖原发布版。线上会话统计从合格事件重算，不读 DWD 全量会话首尾或当前绑定来补算。

## 十种事件属性合同（1.0.0）

每节定义一个独立的 `event_properties` 对象，禁止白名单外字段；列为非空的属性必须出现，列为可空的属性可缺省或为 JSON `null`。属性没有独立 SQL PK/FK，跨事件引用按业务校验处理。`JSON integer`、`JSON number` 必须为 JSON 数字，不能用数字字符串；各状态以其显式枚举为准，不从事件名默认成功。除特别注明外，各值均在首次归一后固定、来源均为合成生成器。

## app_launch

触发：合成应用进程启动或从后台进入前台时记一次；重复回调不发新事件。前台恢复可复用生产方已分配的同一合成会话；不由事件名自动重切会话。计入活动。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| launch_type | TEXT | 否 | 枚举 `cold`、`warm` | 冷启动或非冷启动（含后台恢复） | 合成生命周期模拟 | 固定 | 非敏感合成 |

## app_background

触发：合成应用从前台进入后台时记一次。不计活动；不表示会话必然关闭。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| background_reason | TEXT | 否 | 枚举 `user_leave`、`system_interrupt`、`other` | 进入后台的模拟原因 | 合成生命周期模拟 | 固定 | 非敏感合成 |

## page_view

触发：合成页面完成一次可见展示；同一展示的重传保留 ID，刷新成为一次新展示。计入活动，不上报 URL。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| page_id | TEXT | 否 | 当前应用版本页面合成清单 token | 被展示页面的标识 | 合成页面清单 | 固定 | 非敏感合成 |
| content_category | TEXT | 是 | 受控内容分类，见分类映射 | 页面内容分类，没有则为空 | 合成内容清单 | 固定 | 非敏感合成 |
| service_category | TEXT | 是 | 受控服务分类，见分类映射 | 页面展示的服务分类，没有则为空 | 合成服务清单 | 固定 | 非敏感合成 |

## search

触发：一次合成搜索已完成、结果数量可知时记一次；允许零结果。未完成或执行失败不冒充零结果。计入活动；同一搜索翻页不重复记搜索（主动发起新查询算新搜索）。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| keyword_category | TEXT | 否 | 枚举 `travel`、`shopping`、`learning`、`entertainment`、`other`；不接收原词 | 合成搜索词所属主题 | 合成查询模板 | 固定 | 非敏感合成 |
| result_count | JSON integer | 否 | 0–2147483647 | 本次查询返回的结果数量，允许 0 | 合成搜索结果 | 固定 | 非敏感合成 |
| search_source | TEXT | 否 | 枚举 `global`、`in_app`、`recommendation`、`other` | 搜索发起入口类别 | 合成入口清单 | 固定 | 非敏感合成 |

## click

触发：用户触发一次合成可点击目标时记一次。计入活动；普通点击可以没有搜索引用。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| target_id | TEXT | 否 | 当前应用版本合成目标清单 token | 被点击目标标识 | 合成目标清单 | 固定 | 非敏感合成 |
| search_event_id | UUID 文本 | 是 | 逻辑引用 `fact_user_event.event_id`；目标应为同 `session_id`、同 `app_id`、严格更早的 `search`；不设硬 FK | 区分普通点击和搜索结果点击；转化另有识别主体及时间窗要求 | 合成搜索上下文 | 固定；晚到搜索只影响归因，不重写点击 | 受限合成 |
| content_category | TEXT | 是 | 受控内容分类，见分类映射 | 被点击内容的分类 | 合成内容清单 | 固定 | 非敏感合成 |
| service_category | TEXT | 是 | 受控服务分类，见分类映射 | 被点击服务的分类 | 合成服务清单 | 固定 | 非敏感合成 |

## favorite

触发：成功新增一次合成收藏时记一次。取消收藏、重复回调或失败不发本事件。计入活动。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| favorite_target_id | TEXT | 否 | 当前应用版本合成目标清单 token | 被收藏对象，不代表收藏夹或账户 | 合成收藏目标清单 | 固定 | 非敏感合成 |
| content_category | TEXT | 是 | 受控内容分类，见分类映射 | 被收藏内容的分类 | 合成内容清单 | 固定 | 非敏感合成 |
| service_category | TEXT | 是 | 受控服务分类，见分类映射 | 被收藏服务的分类 | 合成服务清单 | 固定 | 非敏感合成 |

## share

触发：合成分享动作完成后记一次，不以面板打开或关闭为完成。计入活动，不记录收件人。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| share_target_id | TEXT | 否 | 当前应用版本合成目标清单 token | 被分享对象，不是接收对象 | 合成分享目标清单 | 固定 | 非敏感合成 |
| share_channel | TEXT | 否 | 枚举 `in_app`、`external_simulated`、`copy_link`、`other` | 分享渠道类别，不含账号或链接 | 合成分享渠道清单 | 固定 | 非敏感合成 |
| content_category | TEXT | 是 | 受控内容分类，见分类映射 | 被分享内容的分类 | 合成内容清单 | 固定 | 非敏感合成 |
| service_category | TEXT | 是 | 受控服务分类，见分类映射 | 被分享服务的分类 | 合成服务清单 | 固定 | 非敏感合成 |

## purchase

触发：收到合成支付结果/状态变化时记录，一次状态通知只生成一个事件 ID，状态变化使用新事件 ID 并复用相同交易 ID。支付 `success` 计入活动；收入只取 `success` 的 CNY 交易。本批无退款事件。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| product_category | TEXT | 否 | 枚举 `digital_content`、`physical_goods`、`service`、`other` | 合成交易商品类别，不是服务分类键 | 合成商品清单 | 固定 | 非敏感合成 |
| transaction_amount | JSON number | 否 | 十进制 `NUMERIC(18,2)` 逻辑约束：精确、非负，最多两位有效小数及 16 位整数；超出拒绝，不四舍五入 | 以 `currency` 主单位计的交易金额；非成功状态仅作记录 | 合成交易清单 | 固定 | 受限合成 |
| currency | TEXT | 否 | 大写 ISO 4217 代码；仅 `CNY` 参与收入，不作汇率换算 | 交易币种 | 合成交易清单 | 固定 | 非敏感合成 |
| payment_status | TEXT | 否 | 枚举 `success`、`failed`、`pending` | 本次支付状态通知 | 合成支付模拟 | 同事件固定，状态变化另发事件 | 非敏感合成 |
| transaction_id | UUID 文本 | 否 | 全局合成交易标识；不是 DWD PK；收入按它去重 | 关联同一交易的多个支付状态；不是支付账户号 | 合成交易清单 | 同一交易固定 | 受限合成 |
| service_category | TEXT | 是 | 受控服务分类，见分类映射 | 购买的服务分类，不适用则为空 | 合成服务清单 | 固定 | 非敏感合成 |

## registration

触发：合成注册提交得到成功或失败结果时各记录一次，不用打开注册页代替。`success` 时 envelope `user_id` 必须非空且可在 `dim_user` 查到；`failed` 可空。注册不计活动，但成功可计注册转化。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| registration_status | TEXT | 否 | 枚举 `success`、`failed` | 本次合成注册结果 | 合成注册模拟 | 固定 | 非敏感合成 |
| registration_channel | TEXT | 否 | 枚举 `organic`、`campaign`、`referral`、`other` | 注册渠道，不包含活动/邀请个人标识 | 合成注册入口清单 | 固定 | 非敏感合成 |

## login

触发：合成登录提交得到成功或失败结果时记一次，不将会话存在视为成功登录。`success` 时 envelope `user_id` 必须非空且已知；`failed` 可空。只有成功登录计入活动。

| 字段 | 类型 | 可空 | 键/约束 | 业务含义 | 来源 | 更新 | 敏感性 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| login_status | TEXT | 否 | 枚举 `success`、`failed` | 本次合成登录结果 | 合成登录模拟 | 固定 | 非敏感合成 |

## 分类映射（设计）

分类不是 envelope 必填键；`app_category` 从事件的 `(app_id, app_version)` 关联应用维度，不从会话首版本取；`content_category`、`service_category` 仅在以上声明的事件属性里可填，不能假定所有事件都有。规定以下初始词汇，由标签规则版本固定映射。`keyword_category`、`product_category`、`scene_id` 不参与本表映射；`other` 和缺失不强归四场景。同事件若命中同一场景多次仍只算一次场景命中；命中不同场景可分别计数，场景计数相加可以大于事件数。

映射顺序为 `app_category` / `content_category` / `service_category`：

- `travel`：`travel` / `tourism_guide` / `trip_booking`。
- `shopping`：`shopping` / `product_review` / `retail_checkout`。
- `learning`：`learning` / `course` / `course_enrollment`。
- `entertainment`：`entertainment` / `entertainment_media` / `entertainment_subscription`。
- `other`：三类字段均允许 `other`，不映射到上述任一场景。

## 事件如何用于指标（仅设计）

- **线上事实**：只用通过幂等/主体校验且 `is_online_eligible=true` 的事件。用户指标只使用事件发生时已识别的用户；不从会话绑定、设备或后续成功登录/注册追溯历史匿名事件。
- **活动**：`app_launch`、`page_view`、`search`、`click`、`favorite`、`share`，加 `payment_status=success` 的规范 `purchase` 和 `login_status=success` 的 `login`。同一交易的重复成功只取下文全局规范首条计活动，不限币种；收入仍只计 CNY。`app_background`、`registration`、失败登录和非成功购买不计活动，但可按专用合同使用。线上会话用合格事实派生，观测时长不等于前台停留时长。
- **注册转化**：分母按符合资格的会话去重，包含匿名与已识别会话，不用用户作为分母；队列归属、会话资格、首次注册及封账以 [指标口径](metric-definitions.md) 为准。会话生成器不把历史匿名事件改为实名。
- **搜索归因**：合格 `click` 的 `search_event_id` 须显式指向另一合格 `search`，同一已识别 `user_id`、`session_id` 和 `app_id`，且 `search.event_timestamp < click.event_timestamp < search.event_timestamp + 30 分钟`，才是转化候选。严格按发生 instant，不以到达顺序或 UUID 打破同刻，不按关键词猜测；跨午夜或同应用版本变化不天然排除。无引用、无匹配目标或超窗不影响合法点击留存；晚到搜索只影响归因，不重写点击。分母与观察窗以 [指标口径](metric-definitions.md) 为准。
- **收入**：按全局 `transaction_id` 独立去重，仅 `success`、`CNY` 可贡献收入；按 `(ingestion_timestamp, event_id)` 选定首条线上合格成功，后续通知不覆盖，冲突进入对账。合法匿名购买可以保留并用于适用的总体收入；用户收入不补匿名身份。本批无退款事件，不称净收入、不对外币换算。
- **A/B、LTV 与标签画像**：本批只设计，不增加实验事件、不执行计算；A/B 后续需独立版本化的合成分配/曝光合同，LTV 及其他聚合规则见 [指标口径](metric-definitions.md)，标签结果和画像版本见 [数据字典](data-dictionary.md)。
