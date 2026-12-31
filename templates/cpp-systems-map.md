# 领域概念参考清单：C++ 与系统架构（C++ / Systems Engineering）

> **定位说明（重要）**：本文件是**领域概念参考清单 / 种子指南**，**不会被 `/gan-zhong-xue` 在启动时自动加载**。请勿以为把本文件直接复制到 `~/.gan-zhong-xue/` 就能完成地图初始化。
>
> **真实持久化与使用流程**：
> 1. `/gan-zhong-xue` 启动时只读取自己维护的持久化地图：`~/.gan-zhong-xue/map.jsonl`（瘦结构化索引，用于命中与复验调度）和按需检索 `~/.gan-zhong-xue/map.md`（细节库）。
> 2. 实际使用时，当你刚用 Claude Code 改完一段相关代码，启动 `/gan-zhong-xue` 并参考下表里的常见盲区（例如直接说：「参考 `templates/cpp-systems-map.md` 里的 `cpp-lifetime`，就着我刚改的这段 diff 考我」）。
> 3. 一轮真实追问结束后，Skill 会自动以 `>>` 追加方式把脱敏后的抽象概念写入你本机的 `~/.gan-zhong-xue/map.md` 与 `~/.gan-zhong-xue/map.jsonl`，纳入后续复验调度。
> 4. **脱敏红线**：只记录抽象概念与机制边界，禁止写入公司内部模型名、私有数据集路径、密钥或集群 IP。

| 节点 ID | 核心概念 | 常见 Vibe-Coding 盲区 | 建议复验场景 |
|---|---|---|---|
| `cpp-lifetime` | 所有权、移动语义与悬空引用（`std::move` / `string_view`） | 误以为 `std::move` 真执行了移动，或返回局部对象的 `string_view` / `span` | 代码评审中不靠 ASan 指出生命周期风险 |
| `cpp-concurrency` | 锁粒度、内存序（`memory_order`）与无锁队列 ABA | AI 随手写了 `memory_order_relaxed` 却说不清 happens-before 保证 | 多线程压测下定位竞态或死锁顺序 |
| `cpp-abi-build` | CMake 目标传播（PUBLIC/PRIVATE/INTERFACE）与 ABI 兼容 | 改了头文件结构体布局却没重编依赖模块，导致运行时栈破坏 | 跨动态库边界设计稳定 C/C++ 接口 |
| `cpp-io-backpressure` | 异步 I/O、事件循环与背压（Backpressure） | 无界队列在下游慢消费时 OOM，AI 默认代码很少主动写水位线 | 高吞吐日志/采集链路下设计丢弃或阻塞策略 |
| `cpp-perf-cache` | 缓存行伪共享（False Sharing）与数据结构布局（AoS vs SoA） | 只看算法复杂度 O(N)，忽略热路径分配与 cache miss | 用 perf 火焰图解释优化前后差异 |
