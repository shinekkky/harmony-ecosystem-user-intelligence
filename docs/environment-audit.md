# Windows 开发环境审计

检测日期：2026-12-07，UTC+08:00。只读取命令、Windows CIM、注册表安装清单、服务与进程；时间点不同会导致资源用量波动。PASS 表示检查项可用；WARN 表示局限或待核实；FAIL 表示已验证的目标能力不可用，不自动等同于 Batch 0 失败。

| 检查项 | 实际结果 | 状态 | 处理建议 |
|---|---|---|---|
| Windows | Windows 11 家庭中文版 22H2，10.0.22621；Windows PowerShell 5.1.22621.4249。未从 PATH 找到独立 `pwsh.exe` | PASS | 本批用现有 PowerShell 5.1；后续部署前评估系统支持状态 |
| CPU / 内存 | Intel Core i9-13900H，20 逻辑核心；32 GiB 装机、约 31.73 GiB 系统可见；两次脚本采样约 0.91–2.00 GiB 空闲 | WARN | 后续跑数据库前确认资源余量，本批无并行计算依赖 |
| 磁盘 | C: 约 5.28 GiB 空闲；项目位于 D:，约 404.47 GiB 空闲 | WARN | 项目数据放 D:；启动容器前确认 WSL/镜像存储位置与系统盘余量 |
| Python | `python --version`：3.14.7；`py --list`：3.14（默认）、3.12、3.11，后两者实测 3.12.2 / 3.11.7；`pip --version`：26.2.1，属 Python 3.14 | PASS | 已有受支持版本，无需升级；使用目标解释器的 `-m pip` |
| Python 路径及 Conda | `where.exe python` 依次发现 `C:\Python314\python.exe`、用户级 Python312、WindowsApps 别名；PATH 无 `conda`，但注册表和 `D:\miniforge` 下实测 Miniforge Python 3.13.13、Conda 26.3.2；该安装的 `envs` 目录无子环境，不代表其他位置没有环境 | WARN | 默认解释器未在 venv；为开发选择一个明确解释器，不调整 PATH 或现有 Conda 环境 |
| GPU | `nvidia-smi` 成功：RTX 4060 Laptop GPU；显存总量 8188 MiB、使用 44 MiB、工具另报空闲 7914 MiB（驱动保留等可能使字段不能直接相减）。Windows 另报告 Intel Iris Xe Graphics 和 ToDesk 虚拟显示适配器 | PASS | GPU 不参与本批验收 |
| NVIDIA Driver | 工具及驱动版本 566.26；CIM 驱动版本 32.0.15.6626。`nvidia-smi` 显示 CUDA Version 12.7，表示驱动支持，不证明本机已安装 CUDA Toolkit | PASS | 不变更驱动 |
| CUDA 编译工具 | PATH 未找到 `nvcc`，未确认 Toolkit 是否装在其他位置。GPU 存在且驱动可用，这不是显卡或驱动缺失 | WARN | 本项目目前无需 CUDA Toolkit |
| Docker | 未发现 Docker Desktop 标准安装路径或卸载清单项；有 `desktop-linux` 上下文，但不能证明仍已安装。实际找到 Rancher Desktop 1.23.1、CLI 29.5.3-rd、Compose v5.1.4。`default`、`desktop-linux` 的引擎命名管道均不可达，未见对应运行进程；未切换上下文 | FAIL | 不启动、不安装。若后续选择容器路径，人工启动已批准的运行时并确认 `docker version` 有 Server 输出 |
| PostgreSQL | PATH 无 `psql`，没有匹配服务/进程、标准安装目录或已探测的安装注册项；本地可用版本和可连接服务均未确认，不能排除自定义位置或远程服务 | WARN | Batch 0 不需要数据库；开始落库前由维护者确认数据库来源及可用版本 |
| Git | 2.55.0.windows.3；全局 `user.name` 和 `user.email` 都存在（避免发布身份值）。`git status --short --branch` 返回 128：不是 Git 仓库。全局默认初始分支配置为 `main`，并非当前分支；当前无分支、远端或 Git 工作区状态可查 | WARN | 审核后人工初始化；确认作者身份和提交邮箱隐私 |
| Pytest / Ruff | Python 3.14 可用 Pytest 9.1.1、Ruff 0.17.6；裸 `ruff` 不在原始 PATH，Python 模块和用户 Scripts 中现有 `ruff.exe` 均可用 | WARN | 不变更系统 PATH；临时命令作用域使用现有入口，或 `python -m ruff check .` |

## 复查方式

- 在项目根目录执行 `python scripts/environment_check.py`。该脚本的退出码 0 表示审计命令运行并且解释器版本符合范围，**不是**每个外部工具均可用；看相应探针输出的退出码。
- 使用 CIM、常见安装目录和卸载清单互相验证；Windows 中文系统名称以单独的 PowerShell CIM 输出复核。没有改变软件、驱动、PATH、服务或其他项目环境。未运行安装命令。
