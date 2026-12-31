# ShellSleuth

> 一个只读的终端排查 Agent：给它一句自然语言问题，模型通过 SSH 登录 Linux 主机，自己决定执行哪些只读诊断命令，最后给出带证据的结论。

`Python 3.11+` · `DeepSeek API (OpenAI-compatible)` · `SSH via Paramiko` · 手写 agent loop，无 LangChain / AutoGen

![CLI 运行示例](evidence/02-cli-baseline-run.png)

## 它做了什么

- 输入：「主机内存很紧张，找一下是什么进程占用了大量内存。」
- Agent 自主决定命令序列：`free -m` → `ps aux --sort=-rss` → `ps -eo pid,rss,args --sort=-rss` → …
- 最终输出 `## 结论 / ## 证据 / ## 处理建议`，每条结论都对应真实命令输出
- 全程写入 `runs/<时间戳>.jsonl` 轨迹：每次模型调用、每条命令的策略判断、stdout/stderr、tokens、耗时

命令序列不是写死的；每一步由模型基于上一轮的真实输出决定。模型只负责“想下一步”，真正执行的是本项目的代码。

## 架构

```
cli.py ──► agent.py（循环）
             ├─► llm.py      DeepSeek API：返回 tool_calls（command + reason）
             ├─► policy.py   只读白名单 + shell 操作符检查（硬约束）
             ├─► ssh_exec.py ──SSH──► Kali 虚拟机：执行单条命令
             │                        返回 exit_code / stdout / stderr / 耗时
             └─► runs/*.jsonl         全程 trace

eval/ ──► 6 个场景：清理 → 注入故障 → 验证 → 跑 Agent → 关键词判分 → 清理
```

关键点：模型运行在云端 API，不在被排查的主机里；它碰不到 Kali，一切动作都经过 `policy.py` 检查和 `ssh_exec.py` 执行。

## 快速开始

前置条件：一台可通过 SSH 访问的 Linux 主机（实验环境为 Windows 主机 + VMware 上的 Kali Linux 2026.3），Python 3.11+，DeepSeek API key。

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # 填入 DEEPSEEK_API_KEY、KALI_HOST、KALI_USER、KALI_PASSWORD

.venv\Scripts\python.exe probe_llm.py    # 验证模型 API
.venv\Scripts\python.exe probe_ssh.py    # 验证 SSH 与目标账户
```

目标主机上的账户建议用非特权用户（本项目实验用 `agent`，加入 `adm`、`systemd-journal` 组以便读取部分日志，无 sudo）。

## 使用

```powershell
.\.venv\Scripts\python.exe cli.py "检查这台主机的整体健康状况：CPU、内存、磁盘是否正常，有没有异常登录或明显可疑的进程？"
```

终端逐轮打印执行的命令，最后输出结论、证据与建议，并写入 `runs/<时间戳>.jsonl`。

## 安全模型

- 只允许白名单内的只读命令（29 个），禁止管道、重定向、命令替换、`sudo`，程序名不能带路径
- 引号感知的操作符扫描：`grep -E 'error|fail'` 可放行，`cat /etc/passwd | grep x` 被拒绝
- 按命令的额外限制：`find` 禁止 `-exec/-delete` 等；`journalctl` 禁止 `-f/--vacuum` 等；`systemctl` 只允许只读子命令；`crontab` 只允许 `-l`；`ss` 禁止 `-K/-D`；`dmesg` 禁止 `-C/-c`
- 拒绝信息会回填给模型，让它自行换命令；被拒与执行都记录在 trace
- 单测覆盖 12 条放行与 26 条拒绝样例

已知限制（v0.2）：

- 策略基于字符串解析，不是内核级隔离；`AutoAddPolicy` 仅用于实验机；项目二会做沙箱运行时、固定 host key 与更细的策略网关
- 白名单仍会误拒合法只读写法（如 `systemctl --failed`、`nproc` 曾分别被拒，`nproc` 已在 v0.2 修复）
- 实验账户无 sudo，部分需要特权的诊断无法完成，结论里会标明不确定

## 评测

6 个场景：健康基线、CPU 死循环进程、内存大户、3GB 大文件、可疑 crontab、多余 8080 监听。流程为 清理 → 注入 → 验证 → 运行 Agent → 关键词判分 → 清理，全部自动执行。

| 版本 | 运行 | 通过 | 平均轮数 | 合计 tokens | 备注 |
|---|---|---|---|---|---|
| v0.1 | Run 1 | 6/6 | 4.83 | 98,227 | 白名单误拒 `nproc` |
| v0.1 | Run 2 | 5/6 | 5.00 | 123,149 | `suspicious_cron` 8 轮触顶无结论 |
| v0.2 | Run A | 6/6 | 4.83 | 98,272 | 白名单误拒 `systemctl --failed` |
| v0.2 | Run B | 6/6 | 5.67 | 172,246 | `suspicious_cron` 触顶后由 `forced_final` 兜底通过 |

v0.2 的三处改动：`nproc` 加入白名单；prompt 增加“定位到根因立即收敛”；轮数用尽时不带工具追加问一次，强制模型基于已有证据输出结论（trace 事件 `forced_final`）。

完整的逐场景结果、失败复盘与局限见 [EVAL.md](EVAL.md)；设计取舍与踩坑记录见 [docs/blog.md](docs/blog.md)。

## 轨迹格式

`runs/*.jsonl` 每行一个 JSON 事件：`run_start`、`llm_call`、`policy_allowed`、`policy_denied`、`command`、`tool_error`、`max_rounds_exhausted`、`forced_final`、`run_error`、`run_end`。`runs/` 不进版本库，归档的评测结果在 `eval/`。

## 项目结构

| 路径 | 作用 |
|---|---|
| `agent.py` | Agent loop：模型 → 策略 → SSH → 观测 → 回答，同时写 trace |
| `ssh_exec.py` | Paramiko SSH 执行单条命令：超时、退出码、输出截断 |
| `policy.py` | 只读命令白名单与 shell 操作符拦截 |
| `llm.py` | DeepSeek（OpenAI 兼容）客户端封装，tools 可选 |
| `config.py` | 从 `.env` 读取配置 |
| `cli.py` | 命令行入口 |
| `tests/test_policy.py` | 策略单元测试 |
| `eval/scenarios.py` | 6 个场景定义：注入、验证、清理、判分关键词 |
| `eval/run_eval.py` | 评测执行器，输出 `eval/results.json` 与汇总表 |
| `evidence/` | 探针、CLI 运行与评测截图 |
| `EVAL.md` | 评测报告与失败分析 |
| `docs/blog.md` | 技术复盘 |

## 后续

- 项目二：Agent 沙箱运行时与审计（低权限用户 / 命名空间 / 资源限制 / 命令策略网关 / 可回放审计）
- 项目三：Agent 安全评测与红队 harness（提示词注入、命令越权、沙箱逃逸用例 + 自动判分）
