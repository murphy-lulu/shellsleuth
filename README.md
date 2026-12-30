# 终端排查 Agent（Terminal Triage Agent）

> 给一个自然语言问题，Agent 通过 SSH 登录 Linux 主机，自己决定跑哪些只读诊断命令，最后给出带证据的结论。

项目状态：进行中（Windows 主机 + VMware/Kali 虚拟机 + DeepSeek API）。

## 设计边界（v1）

- 手写 agent loop，不用 LangChain / AutoGen 等框架
- 只有一个工具：`run_command`
- 只允许只读诊断命令（白名单 + 危险命令拦截）
- CLI 交互，不做前端
- 全程 JSONL trace，便于评测和失败分析

## 快速开始

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env   # 填入自己的 API key 与 Kali 账户密码
.venv\Scripts\python.exe probe_llm.py
.venv\Scripts\python.exe probe_ssh.py
```

## 使用

```powershell
.\.venv\Scripts\python.exe cli.py "检查这台主机的整体健康状况：CPU、内存、磁盘是否正常，有没有异常登录或明显可疑的进程？"
```

终端会逐轮打印调用的命令，最后给出「结论 / 证据 / 处理建议」，并写入 `runs/<时间戳>.jsonl` 轨迹文件。

## 代码结构

| 文件 | 作用 |
|---|---|
| `config.py` | 从 `.env` 读取配置 |
| `ssh_exec.py` | Paramiko SSH 执行单条命令：超时、退出码、输出截断 |
| `policy.py` | v1 只读命令白名单与 shell 操作符拦截 |
| `llm.py` | DeepSeek（OpenAI 兼容）客户端封装 |
| `agent.py` | Agent loop：模型 → 策略 → SSH → 观测 → 回答，同时写 trace |
| `cli.py` | 命令行入口 |
| `tests/test_policy.py` | 策略单元测试 |

## 安全边界（v1 已知限制）

- 只允许白名单内的只读命令，禁止管道/重定向/命令替换，不支持 sudo
- 策略基于字符串解析，不是内核级隔离（沙箱在项目二做）
- `AutoAddPolicy` 仅用于实验机；项目二固定 host key
- `runs/` 中的轨迹可能包含主机信息，默认不进仓库

## 评测

自建 6 场景评测（5 个故障注入 + 1 个健康基线）。v0.1 两遍分别为 **6/6** 与 **5/6**，第二遍 `suspicious_cron` 因达到最大轮数未输出结论而失败；v0.2 加入收敛 prompt、轮数用尽强制总结（`forced_final`）与 `nproc` 白名单后，连续两遍 **6/6**，其中 Run B 的 `suspicious_cron` 触及上限后被 `forced_final` 兜底通过。token 波动较大（约 1.6 万–2.9 万/场景）。方法、逐场景结果与失败分析见 [EVAL.md](EVAL.md)。

## 里程碑

- [x] D1 环境准备（Kali 快照、SSH、低权限用户）
- [x] D2 仓库骨架 + 模型 API 连通
- [x] D3 SSH 执行模块
- [x] D4 Agent loop + trace
- [x] D5 命令安全策略
- [x] D6 故障场景与评测
- [ ] D7 README 完善、博客、发布

## 评测结果

（待填）

## 失败分析

（待填）
