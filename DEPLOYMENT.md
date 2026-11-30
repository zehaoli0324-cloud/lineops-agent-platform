# 完整部署版：两小时类器官成像挑战

本包补齐原存档缺少的模型 API 网关、harness 启动器、隔离容器初始化、运行记录导出和新运行评分入口。不需要安装 Codex。`ARCHIVE_README.md` 和 `run/harness/` 仍是原研究存档；新运行放在你指定的新目录，不覆盖历史成绩。

## 1. 环境要求

- 宿主机安装 Python 3.11+、Docker Engine 或 Docker Desktop，并启动 Docker。Windows 用 PowerShell 的 `python`，macOS/Linux 通常用 `python3`。
- 建议 Docker 至少分配 4 CPU、6 GB 内存，磁盘预留 3 GB 以上。宿主机不需要 GPU 或科学计算 Python 包。
- 第一次构建需联网拉取固定基础镜像。默认使用原 Linux ARM64 离线 wheel，x64 机器需 Docker ARM64 模拟；也可选择下述原生 x64 依赖构建。
- 在线解题需要你有权访问的 Responses API 服务，支持 function tools、reasoning 和 usage 统计。模型名由服务方提供；历史 `gpt-6.1-sol` 不代表新环境有同名模型。包内没有模型权重。

## 2. 先确认存档完整

在解压后的本包根目录运行：

```sh
python3 regrade.py
python3 -m unittest deploy.test_gateway -v
```

预期历史组件评分 92.5、`component_pass: true`，以及 5 项本地网关测试通过。这些检查不调用模型。

## 3. 不花模型费用的部署自检

```sh
python3 run.py --smoke --output runs/deployment-check-01
```

自检实际构建两个容器，验证公共观测、图像依赖、上下文工具、私有文件隔离、HTTP 模拟网关、工具调用、token 计数、日志导出和两套评分入口。最后生成 `runs/deployment-check-01/deployment-check.json`，其中 `passed: true`。

自检不执行培养任务，因此组件评分不通过是预期结果，不能当成模型成绩。已存在的 output 目录会拒绝覆盖。失败时查看 `harness/*-build.log`、`failure.txt`、`model-usage.json`。

Windows/x64 若没有 ARM64 模拟，可原生构建：

```powershell
python run.py --smoke --native-deps --platform linux/amd64 --output runs/deployment-check-x64
```

原生模式构建时从包索引下载固定版本的 Linux x64 wheels；包内原 wheel 保留不变。版本一致，但二进制与原 ARM64 不同，不能声称逐字节复现。新运行保存镜像 ID 和源文件哈希。Windows/Docker Desktop 环境需在目标机器再次自检。

2026-11-30 验证状态：ARM64 端到端部署自检通过；x64 原生构建在 Docker Hub 下载固定基础镜像时遇到 EOF，尚未完成验证。镜像下载失败先排查 Docker 网络并重新运行，换一个新的 output 目录。默认 ARM64 模式在 x64 上依赖模拟能力，仍需在目标机器自检。

## 4. 接模型运行 harness

只通过宿主机环境变量配置。不要把真实密钥写入本包、命令示例文件或候选容器。

macOS/Linux：

```sh
export LINEOPS_RESPONSES_URL='https://your-provider.example/v1/responses'
export LINEOPS_MODEL='your-available-model'
read -rs LINEOPS_API_KEY
export LINEOPS_API_KEY
python3 run.py --output runs/harness-01
unset LINEOPS_API_KEY
```

`read` 时输入密钥后回车。上面的服务地址和模型名是占位符，需使用你自己的可用配置。

Windows PowerShell：

```powershell
$env:LINEOPS_RESPONSES_URL = 'https://your-provider.example/v1/responses'
$env:LINEOPS_MODEL = 'your-available-model'
$secret = Read-Host 'API key' -AsSecureString
$env:LINEOPS_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
python run.py --native-deps --platform linux/amd64 --output runs/harness-01
Remove-Item Env:LINEOPS_API_KEY
```

网关只在宿主机调用模型服务，不开放外部网关端口；实验室与解题容器只连内部 Docker 网络。解题容器只收到公开题面、客户端和上下文辅助脚本，不挂载宿主目录、私有真值、参考解、密钥或 Docker socket。

模型有 48 请求、300,000 总 token 软限、35,000 输出 token 软限、每响应 7,000 输出 token 和 1,200 秒模型阶段预算。单次在途响应可跨过软限；失败不自动重试，保留已消费请求和原始响应。更换模型或依赖即为新运行，不能要求重现原模型的分数。本入口为 harness 单方案部署，不生成 Codex 对照，也不能标成成对 trial。

## 5. 结果与复评分

`runs/harness-01/` 包含：

- `manifest.json`、`source/`：这次运行冻结的题包、运行器和逐文件哈希。
- `harness/model-*-request.json`、`model-*-response.raw`、`model-usage.json`：真实模型请求、响应、用量。
- `harness/tool-trace.json`、`context-*`、`progress-latest.json`：工具与上下文轨迹。
- `harness/record.json`：独立实验室的权威操作日志；`submission/`：Agent 提交的图像、账本、记忆和交接。
- `harness/result.json`：结束原因、错误及容器清理状态。
- `harness/score.json`：完整 12h 评分；`component-score.json`：本轮 2h/8板组件评分。

```sh
python3 run.py --grade-run runs/harness-01
```

复评分不需要模型 API 或 Docker，需使用产生该新运行的同一版部署包。评分器在容器停止、日志导出后运行，依据日志与证据检查 gate。运行未覆盖完整 12h，完整任务评分不通过是预期，组件成绩单独查看。模型正常结束不意味着题目通过；没有权威日志的启动失败会明确报错，不填造评分。

## 范围

底层仍是 12h 任务服务，此部署版延续已试跑的早期两小时 8 板成像挑战（120 分钟释放截止，135 分钟安全收尾）。未将换液、环境故障、耗材补给纳入这次组件范围。真实历史二维图像与模拟采集、设备和时钟保持来源区别，不能据此声称完成真实培养、分化、活性或三维测量。

API 工具格式参考：[OpenAI 官方 Function calling 文档](https://developers.openai.com/api/docs/guides/function-calling)。第三方服务兼容性和模型可用性需实测。
