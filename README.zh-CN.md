# Agent Recovery Lab

[English](README.md) · [离线 HTML 示例](examples/replay.html) · [v1 事件格式](docs/TRACE.md)

一个 coding agent 的回合结束了。目标文件是否存在？测试通过的是哪一次提交？刚收到的完成通知来自当前任务，还是来自上一次已取消的尝试？这个实验室用同一份有序事件记录运行两条判定规则，让你逐行对照答案。

## 运行五个案例

解压源码，或用 `git clone agent-recovery-lab.bundle agent-recovery-lab` 还原提交历史。在含有本 README 的目录用 Python 3.11 或更高版本执行：

```sh
python -m agent_recovery_lab demo
```

无需安装依赖、登录、模型、密钥或网络。内置案例全部是**合成数据**。朴素规则只要看到传输层的回合结束通知就返回 PASS。证据规则核对目标任务、尝试和修订，要求提交结果已知，并检查回合结束后独立观察到的产物、测试和副作用数量。

| 合成案例 | 朴素 | 证据 | 实际记录中的差异 |
| --- | --- | --- | --- |
| clean | PASS | PASS | 目标修订上有指定文件、通过的检查和一张回执。 |
| missing-artifact | PASS | FAIL | Agent 自述文件存在，随后独立检查发现文件缺失。 |
| stale-revision | PASS | FAIL | 检查通过，但观察者检查了另一次提交。 |
| duplicate-effect | PASS | FAIL | 首次提交的结果未知，重试后产生了两张无害回执，目标只允许一张。 |
| cancelled-handoff | PASS | FAIL | 旧尝试在取消后发来完成事件，新任务还没有自己的结束事件。 |

**只改一项证据。** 对比 `01-clean.json` 和 `03-stale-revision.json`：二者的案例名都是 `note-revision-pair`，当前修订、agent 自述、传输状态、产物 SHA-256 和判分条件完全一致。唯一不同的 JSON 字段，是观察者为 `note-format` 通过回执填入的修订号。旧回执使验证退出 1，HTML 会提示在目标修订上重跑 `note-format` 并记录新的独立结果。内置摘要是声明值；Git smoke test 另用两个真实提交中的文件字节重复这个对照。

## 验证与报告

```sh
python -m agent_recovery_lab verify agent_recovery_lab/cases/01-clean.json --json
python -m agent_recovery_lab verify agent_recovery_lab/cases/03-stale-revision.json --json
python -m agent_recovery_lab report -o replay.html
```

第一条退出码为 **0**。第二条返回 **1** 和原因码 `CHECK_REVISION_MISMATCH`。输入错误返回 **2**。第三条将全部案例写入 `replay.html`，双击即可查看；离线或禁用 JavaScript 都能阅读时间线。源码包内也有[已生成的报告](examples/replay.html)。

## 改一个字段，观察判定变化

1. 把 [examples/minimal.jsonl](examples/minimal.jsonl) 复制为 `my-case.jsonl`。第一行描述目标，随后五行记录开始、结束、产物、检查和观察到的零张回执。
2. 执行 `python -m agent_recovery_lab verify my-case.jsonl --json`，两种判定都通过。
3. 在 `"type":"check"` 那一行将 `"source":"observer"` 改成 `"source":"agent"`。再执行验证。即使记录里仍写着测试通过，验证器也会给出 `CHECK_MISSING`，因为只剩 agent 自述。
4. 执行 `python -m agent_recovery_lab report examples/minimal.jsonl my-case.jsonl -o comparison.html`，打开文件对比两段时间线。

接自己的适配器时，请保留固定案例的目标契约和案例名，将来源改为 `adapter`。按交付顺序记录当前任务与尝试、测试实际使用的完整 Git 修订、独立的产物检查和整个逻辑任务的累计回执数。原始输出没有某项观察时保留缺失状态。将固定 fixture 与适配器文件一同传给 `report`，即可在相同契约下比较。[字段、绑定规则与原因码](docs/TRACE.md)

## 信任边界与测试

PASS 只表示给定记录在声明的来源和顺序下满足该契约。重放无法证明事件真实发生、记录完整或代码正确。工具只读取明确指定的输入文件，记录中的路径和操作名都是文本。它不执行记录中的命令、不采集真实对话、不访问外部系统。

```sh
python -m unittest discover -s tests -v
```

完整测试需要本地 Git。Smoke test 在临时仓库创建两个内容不同的提交，读取真实 Git 对象、执行内容检查并统计一条本地回执。任务与回合事件由测试构造。尚未验证真实 Claude、Codex 或 DSH 集成。

[需求](docs/REQUIREMENTS.md) · [PRD 与同类项目](docs/PRD.md) · [验收记录](docs/ACCEPTANCE.md) · [贡献规范](CONTRIBUTING.md) · [MIT 许可证](LICENSE)
