# 领域学习地图模板：AI Agent 与 MCP 工程（Agent & MCP Engineering）

> 用途：在构建 MCP Server、Claude Code Skill、多 Agent 协作或沙箱运行时，围绕真实 commit 触发 `/gan-zhong-xue`。

| 节点 ID | 核心概念 | 常见 Vibe-Coding 盲区 | 状态 | 待复验场景 |
|---|---|---|---|---|
| `ag-protocol-vs-prompt` | 协议层硬约束 vs Prompt 软约束 | 把关键安全/收敛条件只写在系统提示词里，换个弱模型就失效 | ⚪ 未测 | 评审新功能时区分「必须写进代码」与「可留给 Prompt」 |
| `ag-cold-context` | 冷读上下文隔离（Cold Sub-agent） | 让同一个带历史偏见的会话自审代码，导致盲区被原样继承 | ⚪ 未测 | 设计独立审阅者时精确裁剪输入证据面 |
| `ag-idempotency` | 工具调用幂等性与失败恢复（Fail-closed vs Fail-open） | 网络抖动或进程崩溃后锁文件残留、重复提交或静默跳过校验 | ⚪ 未测 | 模拟超时与半写状态验证自愈逻辑 |
| `ag-sandbox-boundary` | 沙箱边界与凭据最小暴露 | 误把环境变量/宿主目录挂载进 Agent 子进程或写进日志 | ⚪ 未测 | 审计新工具脚本的环境变量与文件读写面 |
