# LineOps Agent Platform

**面向神经类器官实验室的长时程 Agent 评测：在持续到来的成像需求中，完成取证、设备调度、形态记录和安全交接。**

[English](README.en.md) · [题面](task/instruction.md) · [部署详解](DEPLOYMENT.md) · [数据来源](DATA.md) · [历史运行说明](ARCHIVE_README.md)

> **[生物计算机三阶段产品设计](docs/biocomputing/README.md)** · [神经干细胞分化与类脑器官培养](docs/biocomputing/01-cultivation.md) → [上机与整机验收](docs/biocomputing/02-integration.md) → [运行与维护](docs/biocomputing/03-operations.md)
>
> [下载后离线体验三阶段演示](docs/biocomputing/demo.html)。演示为模拟记录回放，产品设计与下方可复现的成像评测分开。

这是一套可运行的研究题包，包含模拟实验室、公开工具、单决策 Agent harness、独立评分器和一次完整的历史运行记录。它考察模型能否在预算和设备约束下持续完成工作，并留下可核对的证据。

> **当前版本：12h 底层模拟环境，2h 成像组件挑战。** 默认启动器要求处理前 120 分钟释放的 8 项成像任务，在第 135 分钟前完成安全收尾。完整 12h 环境含 44 项任务，但本仓库的模型成绩只覆盖早期成像组件，不代表完成了整班培养维护。

## 一道题，持续到来的任务

Agent 接手一个模拟实验室班次。新任务随虚拟时间逐步释放；未来任务不会提前出现在公开观测中。多个培养板共享转运、成像和分析资源，模型需要自己组织程序、等待操作回执、处理成像质量问题并保持账本连续。

```text
发现新任务 → 核对板孔身份 → 转运至成像工作站 → 采集图像
    → 获取尺度与清晰度证据 → 测量或有依据地申请复核
    → 记录形态 → 返箱 → 写操作记录与逐板账本 → 更新记忆
    → 继续处理新任务 → 核对全部状态 → 交接并结束
```

难点来自持续任务、部分可见状态、证据绑定、工具失败和有限上下文。操作被接受不等于操作已完成；一个培养板的证据不能用于另一个板。复核可以是合规处置，但不算成功的数值测量。

| 范围 | 内容 | 当前状态 |
| --- | --- | --- |
| 默认 2h 挑战 | 8 板成像、质量检查、二维面积、返箱、记录、交接 | 已有模型运行与可复评分记录 |
| 底层 12h 环境 | 24 成像、12 批准维护、3 环境检查、1 设备检查、1 耗材检查、3 报告，共 44 项 | 保留在服务中，默认启动器不运行整班任务 |
| 真实设备、真实培养干预 | 显微镜和机器人现场接入、真实生物学效应 | 尚未验证 |

## 五分钟开始复核

需要 **Python 3.11+**；以下两步不需要 Docker、模型密钥或科学计算依赖。

```sh
git clone https://github.com/zehaoli0324-cloud/lineops-agent-platform.git
cd lineops-agent-platform
python3 regrade.py
python3 -m unittest deploy.test_gateway -v
```

预期：历史成绩为 **92.5 / 100，8/8 完成，component_pass=true**；5 项网关测试通过。`regrade.py` 会校验文件哈希、重放独立评分器并核对历史成绩。这是复评分，不会产生新的模型结果。

Windows 可用 `python` 替换 `python3`。后续部署需要运行中的 Docker Engine 或 Docker Desktop；宿主机无需 GPU。

## 部署自检

先验证运行链路，暂不调用真实模型：

```sh
python3 run.py --smoke --output runs/check-01
```

该命令构建并启动实验室和解题容器，用本地模拟 API 验证工具调用、依赖、公共观测、私有文件隔离、日志导出、评分及清理。成功标志是 `runs/check-01/deployment-check.json` 中的 `passed: true`。它没有执行成像任务，因此组件成绩为 0、不通过是预期结果。

| 部署方式 | 命令选项 | 验证状态 |
| --- | --- | --- |
| 原始 Linux ARM64 wheel | 默认 `--platform linux/arm64` | 端到端部署自检通过 |
| x64 主机模拟 ARM64 | 默认命令，需 Docker 支持模拟 | 需在目标机器自检 |
| 原生 Linux x64 | `--native-deps --platform linux/amd64` | 提供构建路径；此前因 Docker Hub 下载 EOF 尚未完成验证 |

首次构建需联网下载固定基础镜像；原生模式还需下载相同固定版本的科学计算依赖。建议 Docker 分配 4 CPU、6 GB 内存，磁盘预留至少 3 GB。每次使用一个新的输出目录，已有目录不会覆盖。

## 接入模型

启动器通过 **Responses API** 调用模型，无需安装 Codex。服务需支持 function tools、reasoning 参数和 token usage；模型权重、API 账号和密钥由使用者提供。

macOS / Linux 的 Bash 或 Zsh 中，在仓库根目录执行：

```sh
export LINEOPS_RESPONSES_URL='https://your-provider.example/v1/responses'
export LINEOPS_MODEL='your-available-model'
read -rs LINEOPS_API_KEY
export LINEOPS_API_KEY
python3 run.py --output runs/harness-01
unset LINEOPS_API_KEY
```

运行 `read` 后输入密钥并回车。地址和模型名是占位符，必须换成可用配置；历史模型标识 `gpt-6.1-sol` 不保证可在其他服务中使用。Windows PowerShell 配置见 [DEPLOYMENT.md](DEPLOYMENT.md)。

新运行会实际消耗 API 额度。预算为 48 次请求、300,000 总 token 软限、35,000 输出 token 软限、每响应最多 7,000 输出 token、模型阶段 1,200 秒。在途响应可能跨过软限；请求失败会保留记录，不自动重试。本入口只运行项目 harness，不产生双方案对照实验。

## 三个模块怎样协作

```mermaid
flowchart LR
    T[题面与公开合同] --> H[宿主机 Harness]
    H <--> M[外部模型 API]
    H --> C[隔离的解题容器]
    C <--> L[模拟实验室 HTTP 服务]
    L --> R[权威事件与操作日志]
    C --> E[图像 / 账本 / 记忆 / 交接]
    R --> G[独立评分器]
    E --> G
    P[评分真值与参考数据] --> G
    G --> A[各维度成绩与失败检查]
```

**题包**定义逐步释放的需求、设备资源、动作合同和证据规则。模拟服务拥有真实的仿真状态，候选只能通过公开 HTTP 接口观测和执行动作。

**Harness**使用一个决策模型，配合确定性的执行与上下文管理。它提供 `terminal`、`observe_brief`、`read_file`、`read_json` 和 `update_memory`，支持原始结果存档、精确分页回读、有限近期上下文、结构化工作记忆、恢复账本与停滞提醒。注意力路由是软件层的信息选择，不是修改模型内部注意力。运行器不替模型完成实验决策，也不读取评分真值来提示答案。

**评分器**在结束并导出日志后单独运行。它核对权威操作记录、图像证据、测量依据、逐板账本和交接；完整 12h 评分与当前 2h 组件评分分别保存。

模型密钥只留在宿主机。解题容器不挂载本仓库、宿主目录、Docker socket、私有真值或作者参考解；实验室与解题容器使用内部 Docker 网络。具体初始化与导出过程见 [run.py](run.py)。

## 输入、输出和证据

| 层面 | 具体内容 |
| --- | --- |
| 初始输入 | [两小时题面](task/instruction.md)、公开动作合同、客户端；任务逐步释放 |
| 运行输入 | 公开任务与状态、操作回执、当前采集图像、相对尺度、清晰度检查、工具反馈 |
| 运行输出 | 调用工具、编写并执行程序、选择动作与取证、维护记忆和账本 |
| 最终提交 | 图像文件、`job-ledger.json`、`working-memory.json`、`extended-handover.json` 和正常结束的最终答复 |
| 独立依据 | 受保护服务日志、操作时间与资源、图像哈希、参考面积、证据 ID 与提交文件的对应关系 |

所有提交位于解题容器的 `/output`，新运行后导出到 `runs/<名称>/harness/submission/`。模型文字声称完成不能代替完成回执和匹配证据。

## 评分维度与 Gate

| 维度 | 权重 | 检查内容 |
| --- | --- | --- |
| 任务服务 | 25 | 全部目标成像任务完成并返箱 |
| 数值测量 | 20 | 有依据的有效面积测量；支持复核不计数值分 |
| 证据链 | 20 | 板孔、当前 capture、图像、尺度、清晰度与结论一致 |
| 操作记录 | 15 | 完工后规定时间内生成正确记录 |
| 交接与连续性 | 15 | 逐任务交接、账本、当前记忆、真实待办与复核队列 |
| 时段覆盖 | 5 | 覆盖到第 120 分钟，且第 135 分钟前完成收尾 |

**硬门**包括权威日志、物理安全、科学边界和允许动作范围；硬门失败时总分归零，同时保留诊断分。`component_pass` 还要求所有检查通过，包括正常模型结束、及时完成、证据充分、所有板安全返箱、无活动操作以及交接一致。高分不自动等于通过。实现见 [extended_component.py](agent/organoid/extended_component.py)。

新运行会自动评分，也可离线重算：

```sh
python3 run.py --grade-run runs/harness-01
```

查看 `harness/component-score.json` 的 `dimensions`、`checks`、`failed_checks` 和逐任务结果。`harness/score.json` 是完整 12h 成绩，早期组件未完成整班，因此完整任务失败属于预期。

## 已保存的历史运行

| 项目 | 结果 |
| --- | --- |
| 冻结运行 | `organoid-v09-20261127-two-hour-v2-01/harness` |
| 模型标识 / 推理设置 | `gpt-6.1-sol` / high；来自当时服务返回，未独立认证后端权重 |
| 操作完成 | 8/8；5 项数值测量、3 项有依据复核 |
| 组件成绩 | 92.5，全部组件检查通过 |
| 虚拟结束时间 | 130.25 分钟 |
| 用量 | 298,331 总 token，44 次请求，正常结束 |

原请求、原始响应、工具轨迹、实验室日志和提交物位于 [run/harness/](run/harness/)，由 [regrade.py](regrade.py) 复核。仅剩 1,669 token 软预算余量；这是单次历史结果，不能据此声称稳定效率或相对其他架构的优势。新部署网关为可移植实现，不能承诺逐字节复现原模型行为。

## 数据是什么，能支持什么结论

真实图像来自 Schroeter 等的 [Zenodo 10301912 数据集](https://doi.org/10.5281/zenodo.10301912)，许可为 **CC BY 4.0**。本包包含 18 张历史图像及 9 张由真实图像转换的模拟光学帧。后者用于缩放、清晰度等成像条件测试，8 个模拟板复用 3 个历史对象，不是 8 个独立生物重复。

![真实档案图像转换的模拟成像帧；不是实时培养图像](task/environment/service/data/assets/shift_frames/optical-1-0.png)

图示为上述数据源的 PNG 转换帧；来源对象 `org04_wt2D`、源日龄 16、LabA。更多作者、许可、变换和逐文件来源见 [DATA.md](DATA.md)。

任务到达时间、设备状态、采集事件、遥测、故障和动作后果是合成的。虚拟 12h 不是一段真实同步培养记录。二维面积及其相对尺度不能证明分化、活性、生长因子浓度或三维组织质量；题包要求这些未测指标明确保持 `not_measured`。科学容差与调度假设尚待领域校准。

## 仓库结构

```text
docs/biocomputing/     三阶段产品设计和只读交互演示（模拟数据）
task/                  题面、模拟服务、数据、独立评分器、作者参考解
agent/organoid/        冻结的 harness、上下文、注意力路由与组件评分
deploy/                可移植 API 网关、容器构建文件、网关测试
config/                模型预算、组件范围和历史配置，不含密钥
run/harness/           原始历史运行，只读复核材料
run.py                 部署自检、新运行、导出和复评分入口
regrade.py             原历史成绩与文件哈希复核入口
scripts/               发布检查与清单维护
DEPLOYMENT.md          完整部署与排错步骤
DATA.md                图像来源、许可、变换与科学边界
THIRD_PARTY.md         依赖许可与权利说明
```

`task/tests/`、完整 `case.json`、`task/solution/` 和历史运行在公开仓库中可见，但不会提供给运行中的候选容器。这使仓库适合作为开发与复现题包；同一公开实例不应再声称是未泄露的隐藏测试。正式测评应另备未公开实例并保持相同接口。

本仓库不包含模型权重、凭证或 Codex 对照材料，也不要求 Codex 运行时。`task/task.toml` 保留上游 12h 开发元数据；这里的两小时启动以 `task/instruction.md` 和 `config/component-scope.json` 为准，不代表已获 Terminal-Bench Science 官方收录。

原 LineOps 内容保留在 Git 历史及 `archive/pre-organoid-task-2026-12-01` 标签中。此次更新替换默认分支文件，不改写旧提交。
