[English](README.en.md) | [中文](README.md)

# 干中学 (Learning by Doing)

> **治 vibe-coding 的病：交付物在涨，理解没跟上。**
>
> 一个 Claude Code Skill：就着一段你在场的真实代码改动，用苏格拉底式追问 + 冷读 sub-agent + 持久化本地知识地图（`~/.gan-zhong-xue/`），把「认得」变成「真懂、能复述、能迁移」。

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Claude Code Plugin](https://img.shields.io/badge/Claude%20Code-Plugin%20Marketplace-black)](#30-秒上手)
[![Domain Checklists](https://img.shields.io/badge/Domain%20Checklists-3%20Included-green)](#fork-与领域参考清单)

![干中学演示 — 围绕真实改动触发苏格拉底追问、暴露盲区并更新本地知识地图](assets/demo.gif)

你在用 Claude Code 高速交付。但交付物里有一部分是「甩手让 AI 做了、自己没真懂」的——AI 干活时早解释过，你没接住。这个 skill 不是再讲一遍，是**认知健身房，不是问答 bot**。先让你猜、逼你想，不直接喂答案——**费力是功能，不是 bug**。

> 哲学锚：「知之为知之，不知为不知，是知也」/「绝知此事要躬行」/「少就是多」。

---

## 30 秒上手

```bash
/plugin marketplace add ly8427/gan-zhong-xue
/plugin install gan-zhong-xue@gan-zhong-xue
```

然后干你的活。干到一半想搞懂 AI 正在做的这步，或提交完回头补一个没懂的改动，**三档触发**（由稳到自然）：

- **最稳**：敲 `/gan-zhong-xue`（slash 命令只认这个名字；`/干中学` 不触发）
- **自然**：说一句明确意图——「干中学」/「帮我搞懂你刚才做的这步」/「这个 commit 我说不清」；任务中途也行：「等等这步我没懂」/「为什么这么改」
- ⚠️ 太泛的「我不懂，给我讲」不一定触发——这 skill 要的是「搞懂一段我在场的真实改动」的意图，泛泛问代码不稳定命中

它会陪你走一轮。**建议配强模型**（Opus 级），弱模型容易倒瀑布、问法生硬。

⚠️ **请诚实说「不知道」**——不丢人，是让它接住你的信号；不懂装懂只会喂歪你的地图。

---

## 它和「再开个会话让 AI 讲一遍 repo」有什么不同

| 维度 | 普通 AI 讲解 | 干中学（`/gan-zhong-xue`） |
|---|---|---|
| 交互姿态 | 直接灌答案，听完觉得懂了、隔天就忘 | 先让你猜、暴露盲区，再围绕真实改动追问 |
| 持久化载体 | 一次性聊天记录，关掉即消失 | 跨会话持久化本地知识地图（`~/.gan-zhong-xue/map.md` + `map.jsonl`） |
| 验证机制 | 无验证 | 带时间戳与「待复验」状态，用未来行为证伪过去地图 |
| 防漏题隔离 | 同会话自带上下文偏见 | **冷读 sub-agent** 不看对话历史，防作者盲区与漏答案 |

**两种模式**：
- **掌舵**（任务中调用）：干到一半追问 → 掌控方向、帮 AI 避开错路。回报当下兑现，最顺人性。
- **学习**（提交后回看）：补「我到底 ship 了什么」。

---

## Fork 与领域参考清单

想按自己的技术栈梳理常见 vibe-coding 盲区？`templates/` 提供了 3 套**领域概念参考清单 / 种子指南**（注：**这些文件是参考材料，不会被 Skill 启动时自动加载**——请勿直接复制到 `~/.gan-zhong-xue/` 期待自动生效；实际使用时在真实改动中触发 `/gan-zhong-xue` 并指明想重点检验的盲区，Skill 会在本轮结束后自动以 `>>` 追加写入 `~/.gan-zhong-xue/map.md` 与 `~/.gan-zhong-xue/map.jsonl`）：

- **[模型后训练（Model Post-Training）参考清单](templates/post-training-map.md)**：覆盖 SFT Loss Mask、LoRA 缩放、DPO Beta、GRPO 组内优势、RLVR Verifier 防作弊与评测泄漏。
- **[C++ 与系统架构参考清单](templates/cpp-systems-map.md)**：覆盖生命周期、内存序并发、CMake ABI、异步背压与缓存行布局。
- **[AI Agent 与 MCP 工程参考清单](templates/agent-engineering-map.md)**：覆盖协议硬约束 vs Prompt 软约束、冷读隔离、幂等性与沙箱边界。

欢迎 Fork 定制或提交 PR 贡献新的领域参考清单！详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## 隐私边界（请区分持久化层与模型推理层）

跑在你**真实工作代码**上（可能是公司代码），请明确区分两层边界：
- **Skill 本地持久化地图（`~/.gan-zhong-xue/`）**：`map.md`、`map.jsonl`、`pending.md` **只写入你本机磁盘**（权限 `700`），Skill 本身不向任何第三方发送遥测或上传地图；且硬性禁止写入具体值（芯片型号、寄存器地址、IP、密钥、公司名、产品名、内部路径）——只记抽象后的概念。
- **底层 LLM 推理传输**：本工具是运行在 Claude Code 里的 Skill；你在当前会话里让 Claude Code 查看的代码改动与追问对话，仍会按照你在 Claude Code 中配置的模型服务商（Anthropic 或你自建/代理端点）的策略进行推理处理。请遵循你所在团队对代码接入 LLM 的合规要求。

---

## 诚实的局限（请读）

- **目前大部分「它有用」的证据来自设计者本人。** 要真证伪，需要更多独立使用者实测——欢迎试用后提交反馈。
- 判断型深渊（「该改哪个 if」「这架构三个月后会不会烂」）没有当场裁判，真相要等时间和线上后果——它不伪装成评分器，只训练你「诚实面对自己懂没懂」。

---

## 反馈与延伸阅读

跑完一轮，请开一个 issue，用 [反馈模板](.github/ISSUE_TEMPLATE/feedback.md) 告诉我三件事——尤其那句「这个改动我原来没想到的是 ___」。那是它唯一在乎的成功信号。

- [English README](README.en.md)
- [一段真实的一轮（示例）](examples/real-round-1.md)
- [设计记录](docs/design.md)
- [参与贡献](CONTRIBUTING.md)

## License

[MIT](LICENSE)
