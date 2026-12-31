# 领域概念参考清单：AI Agent 与 MCP 工程（Agent & MCP Engineering）

> **定位说明（重要）**：本文件是**领域概念参考清单 / 种子指南**，**不会被 `/gan-zhong-xue` 在启动时自动加载**。请勿以为把本文件直接复制到 `~/.gan-zhong-xue/` 就能完成地图初始化。
>
> **真实持久化与使用流程**：
> 1. `/gan-zhong-xue` 启动时只读取自己维护的持久化地图：`~/.gan-zhong-xue/map.jsonl`（瘦结构化索引，用于命中与复验调度）和按需检索 `~/.gan-zhong-xue/map.md`（细节库）。
> 2. 实际使用时，当你刚用 Claude Code 改完一段相关代码，启动 `/gan-zhong-xue` 并参考下表里的常见盲区（例如直接说：「参考 `templates/agent-engineering-map.md` 里的 `ag-protocol-vs-prompt`，就着我刚改的这段 diff 考我」）。
> 3. 一轮真实追问结束后，Skill 会自动以 `>>` 追加方式把脱敏后的抽象概念写入你本机的 `~/.gan-zhong-xue/map.md` 与 `~/.gan-zhong-xue/map.jsonl`，纳入后续复验调度。
> 4. **脱敏红线**：只记录抽象概念与机制边界，禁止写入公司内部模型名、私有数据集路径、密钥或集群 IP。

| 节点 ID | 核心概念 | 常见 Vibe-Coding 盲区 | 建议复验场景 |
|---|---|---|---|
| `ag-protocol-vs-prompt` | 协议层硬约束 vs Prompt 软约束 | 把关键安全/收敛条件只写在系统提示词里，换个弱模型就失效 | 评审新功能时区分「必须写进代码」与「可留给 Prompt」 |
| `ag-cold-context` | 冷读上下文隔离（Cold Sub-agent） | 让同一个带历史偏见的会话自审代码，导致盲区被原样继承 | 设计独立审阅者时精确裁剪输入证据面 |
| `ag-idempotency` | 工具调用幂等性与失败恢复（Fail-closed vs Fail-open） | 网络抖动或进程崩溃后锁文件残留、重复提交或静默跳过校验 | 模拟超时与半写状态验证自愈逻辑 |
| `ag-sandbox-boundary` | 沙箱边界与凭据最小暴露 | 误把环境变量/宿主目录挂载进 Agent 子进程或写进日志 | 审计新工具脚本的环境变量与文件读写面 |
