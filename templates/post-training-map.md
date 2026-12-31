# 领域概念参考清单：模型后训练（Model Post-Training）

> **定位说明（重要）**：本文件是**领域概念参考清单 / 种子指南**，**不会被 `/gan-zhong-xue` 在启动时自动加载**。请勿以为把本文件直接复制到 `~/.gan-zhong-xue/` 就能完成地图初始化。
>
> **真实持久化与使用流程**：
> 1. `/gan-zhong-xue` 启动时只读取自己维护的持久化地图：`~/.gan-zhong-xue/map.jsonl`（瘦结构化索引，用于命中与复验调度）和按需检索 `~/.gan-zhong-xue/map.md`（细节库）。
> 2. 实际使用时，当你刚用 Claude Code 改完一段相关代码，启动 `/gan-zhong-xue` 并参考下表里的常见盲区（例如直接说：「参考 `templates/post-training-map.md` 里的 `pt-sft-mask`，就着我刚改的这段 diff 考我」）。
> 3. 一轮真实追问结束后，Skill 会自动以 `>>` 追加方式把脱敏后的抽象概念写入你本机的 `~/.gan-zhong-xue/map.md` 与 `~/.gan-zhong-xue/map.jsonl`，纳入后续复验调度。
> 4. **脱敏红线**：只记录抽象概念与机制边界，禁止写入公司内部模型名、私有数据集路径、密钥或集群 IP。

## 概念节点清单（按工程依赖排序）

| 节点 ID | 核心概念 | 常见 Vibe-Coding 盲区（AI 替你写了但你未必真懂） | 建议复验场景 |
|---|---|---|---|
| `pt-sft-mask` | SFT Loss Masking（只对 assistant token 算 loss） | 把 prompt token 一起算进 loss，或 chat template 特殊 token 错位导致 EOS 学崩 | 下次改数据 collator 时能否手画 `labels = -100` 边界 |
| `pt-lora-target` | LoRA 注入位点与 Rank / Alpha 缩放 | 只改 `q_proj, v_proj` 却说不清为何 MLP 层影响推理任务，或分不清 `alpha/r` 的梯度尺度效应 | 切换新基座模型时能否不查文档解释超参联动 |
| `pt-dpo-beta` | DPO 隐式奖励与 `beta` / Reference Model 约束 | 以为 DPO 不需要 ref model 显存，或 `beta` 调太大/太小时说不清 KL 漂移方向 | 出现 reward hacking / 回答变啰嗦时定位根因 |
| `pt-grpo-group` | GRPO 组内相对优势（Group Relative Advantage） | 分不清组大小 G、方差归一化与无 Critic 带来的方差代价，或 reward 稀疏时全组优势归零 | 设计 Code/Math Verifier 奖励函数时避免梯度坍塌 |
| `pt-verifier-hack` | 可验证奖励（RLVR / Verifier）与作弊面 | 单测通过不等于解法正确（过拟合样例、修改测试桩、超时边界） | 写 Verifier 沙箱时提前堵住至少 3 类 reward hacking |
| `pt-eval-leak` | 评测集泄漏与分布外泛化（OOD） | 训练集 loss 降了就以为能力涨了，忽略 format 过拟合与 benchmark 污染 | 对比 base vs post-trained 模型时设计反例测试 |

## 推荐触发方式（配合真实改动）

1. 当 AI 刚帮你改完一段 `loss.py` / `trainer.py` / `verifier.py`，不要急着 commit，直接输入：`/gan-zhong-xue`（可附带指出你想重点检验上表中的哪个节点）。
2. 强迫自己先猜「如果把某个超参/mask 改反，训练曲线和生成样本会怎么坏」，再让冷读 sub-agent 校验你的盲区，由 Skill 自动追加记录进 `~/.gan-zhong-xue/map.md` 和 `map.jsonl`。
