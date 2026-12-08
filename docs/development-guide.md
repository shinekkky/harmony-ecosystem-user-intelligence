# 开发规范

## 本地工作流

1. 先读[架构](architecture.md)、[数据字典](data-dictionary.md)、[埋点规范](event-tracking-spec.md)和相关领域口径；有冲突时先明确迁移与兼容策略，再写代码。检查当前环境，不把系统或其他项目当作安装目标。
2. 用明确的 Python 解释器和独立项目虚拟环境。安装命令见 [README](../README.md)，不修改系统 PATH。开发仅使用 synthetic 事件或内联小型 fixture。
3. 在项目根目录执行 `python scripts/environment_check.py`、`python -m pytest -q` 和 `ruff check .`。PATH 缺少 Ruff 入口时使用 `python -m ruff check .`，说明原因。不把未运行的 PostgreSQL、API 或业务测试写成通过。
4. 开启后续批次前，由维护者审核模型、数据口径、本地资源与范围，不直接提交、推送或进入下一批。

## 代码与测试

- Python 使用 `src` 布局、PEP 8、类型注解和 Ruff (`E/F/I/UP/B`)，模块勿导入时连库或读取本地配置。业务逻辑实现时保持与采集、读模型和接口隔离。
- 单元测试验证正常、异常、边界和稳定性，不依赖网络、真实数据或数据库。未来集成测试把 PostgreSQL 和临时数据目录显式注入，独立于 `unit/`。fixture 小而确定；不使用空测试或跳过测试报告通过。
- 修改事件结构时同步 Schema 版本、数据字典、埋点和兼容测试；修改标签/指标规则时更新版本并明确旧数据回补。SQL 命名用小写下划线，按粒度和血缘审查唯一键、外键与重跑行为。

## 配置、日志和凭证

- [config.toml](../configs/config.toml) 集中管理三套 profile。加载器要求显式配置路径；环境选择：函数参数 > 进程 `HARMONY_ENV` > `development`。`test` 使用小参数；`production` 仅表示合成演示环境，不放真实数据。`seed`、`window_start`、`window_days`、`user_count` 固定输入；后续生成器还须固定生成器版本、随机算法与输出排序，并把参数写入运行清单。
- [.env.example](../.env.example) 是变量清单；Batch 0 不自动加载 `.env`，也不读取保留的 `HARMONY_DATABASE_URL`。真实连接串仅在后续服务环境由密钥管理系统或进程环境注入；不硬编码、不提交、不打印。
- 后续日志走标准库 logging，结构化记录 UTC 时间、模块、级别、批次/追踪 ID、计数和原因码；不要记录连接串、原始敏感属性或真实个人信息。本批无长期运行服务，暂不添加无效日志配置。

## 数据与发布

数据只在项目工作区的 [data/](../data/) 或审核批准的位置生成，默认不纳入 Git。落盘文件、运行清单、后续对外响应均明确 `synthetic`。规范化、精确重放、冲突、迟到和匿名处理分别出具计数；重放和冲突不增加事实，超迟保留合法事实但不进入默认统计，匿名事实不计已识别用户 UV。Batch 0 没处理数据，因此无实际行数影响。人工回补需要记录范围、原因与发布修订。

## 合成数据生成（Batch 1.1）

- 配置在 `configs/generation_{small,medium,large,anomaly}.toml`；默认测试使用 small，large 不进入默认测试。
- 生成命令：`python scripts/generate_synthetic_data.py --profile small`；检查命令：`python scripts/inspect_synthetic_data.py --input data/generated/small`。
- 生成结果只写入被 Git 忽略的 `data/generated/`，不是正式采集/数仓落盘；不得提交导出数据或把 anomaly 数据混入 clean。
- 固定种子复现以 `metadata.json` 的 `dataset_digest` 和实体 JSONL 内容为准；`generated_at_utc` 不参与 digest。
- 新增生成参数时同步配置加载校验、clean/anomaly 边界、数据合同文档和测试；不得降低校验器标准来让测试通过。
