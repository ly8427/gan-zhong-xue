# 领域学习地图模板：C++ 与系统架构（C++ / Systems Engineering）

> 用途：在用 Claude Code 编写或重构现代 C++（C++17/20/23）、并发、内存管理、IPC 或工业级后端代码时，围绕真实改动触发 `/gan-zhong-xue`。

| 节点 ID | 核心概念 | 常见 Vibe-Coding 盲区 | 状态 | 待复验场景 |
|---|---|---|---|---|
| `cpp-lifetime` | 所有权、移动语义与悬空引用（`std::move` / `string_view`） | 误以为 `std::move` 真执行了移动，或返回局部对象的 `string_view` / `span` | ⚪ 未测 | 代码评审中不靠 ASan 指出生命周期风险 |
| `cpp-concurrency` | 锁粒度、内存序（`memory_order`）与无锁队列 ABA | AI 随手写了 `memory_order_relaxed` 却说不清 happens-before 保证 | ⚪ 未测 | 多线程压测下定位竞态或死锁顺序 |
| `cpp-abi-build` | CMake 目标传播（PUBLIC/PRIVATE/INTERFACE）与 ABI 兼容 | 改了头文件结构体布局却没重编依赖模块，导致运行时栈破坏 | ⚪ 未测 | 跨动态库边界设计稳定 C/C++ 接口 |
| `cpp-io-backpressure` | 异步 I/O、事件循环与背压（Backpressure） | 无界队列在下游慢消费时 OOM，AI 默认代码很少主动写水位线 | ⚪ 未测 | 高吞吐日志/采集链路下设计丢弃或阻塞策略 |
| `cpp-perf-cache` | 缓存行伪共享（False Sharing）与数据结构布局（AoS vs SoA） | 只看算法复杂度 O(N)，忽略热路径分配与 cache miss | ⚪ 未测 | 用 perf 火焰图解释优化前后差异 |
