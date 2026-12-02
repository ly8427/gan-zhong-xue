# Changelog

## v1.2.1 — 2026-12-02

**board #130 评审批（PR #8）：D8/D9/D10 三缺陷修复 + 词法底座共享 + 版本号单一来源工具，含 gemini 优化文档残余项与冷agent对抗性复审、GPT 外审、Bugbot、grok 实跑多轮逐条收口（评审帖 #130 三轮收敛、四家全票通过后实施）。**

- **D8 捕获并发原子性（`hooks/gzx-capture.py`）**：同仓库短窗口多次提交改为逐上下文分别落账（多记录循环，按 sha 去重合并），每条记录独立走 `lock_append_commit_unique` 并核对返回码，失败带 stderr 诊断；numstat 钉在已记录 sha 上；输出强制 UTF-8（Windows cp1252 控制台打印中文即崩的根因同源修复）。
- **D9 heredoc 官方豁免词法化（`hooks/gzx-guard.py`）**：删除两条正则豁免，改为词流形态判定（写入器 / CLI 两种形态；定界符引号 / chomp / 末行唯一性检查；身份不符与形态不符分别报规则名）。解释器选项豁免改封闭白名单：裸 `-u/-B/-E/-I/-s`；附属 `-W` 仅六种纯告警动作；附属 `-X` 仅已审安全值清单（`presite` 排除——GPT 二审洞）。**裸 `-W/-X` 不豁免**（grok #3141 实跑 + Bugbot 4735001371：附属形态吞下一个参数，官方 CLI 不再被执行、cwd 同名假件可经 heredoc stdin 运行）。
- **D10 cwd 臂（部分实施）**：`classify(cmd, tool_cwd=None)` 贯通身份链，相对路径按 hook 事件 cwd 归一，官方目录在 cwd 下时正确放行；命令名位裸名保持 hook-PATH fail-closed 语义不变（PATH 臂留待实测后再议；L4 环境变量注入为已登记代价，见 `docs/mechanism.md`「已知代价与边界」）。
- **B2 词法底座共享（`hooks/gzx_shell_lexer.py`，新增叶子模块）**：capture 的切词表自 guard 迁出共享，漂移由不变量负例钉死；docstring 披露冒号接回跨空白合并的已知局限。
- **C2 版本号单一来源**：`hooks/gzx_version_sites.py`（七锚点站点清单 + 权威版本解析 + 插件元数据两件清单）+ `scripts/bump-version.py`（两阶段：全部站点校验通过才动笔；锚点多标签 / 缺文件 / version 值多命中 fail-closed；matcher.json 有意不在同步集，不变量钉「bump 后字节不变」）。发布工具首版漏掉插件元数据两件，本次发布被集成套件 P2 检查拦下后补齐（`plugin.json` / `marketplace.json` 随权威值同步）。
- **测试与 CI 扩编**：heredoc 规则名断言（含 `-Xpresite` 拒、裸 `-W/-X` 拒、`-Xutf8=1` / `-Werror` 放行）；事务性 bump 判别负例（站点已改 + 末锚点破坏 ⇒ 零部分写入）；双仓库双提交落账端到端；selftest 失败 / 跳过计数先行初始化（dsh 灯修复）；CI 矩阵新增 macOS（bash 3.2 兼容）。
- **对抗性复审逐条收口**：冷agent（零上下文，15 格 heredoc 探针 + 5 项变异全部证实守卫行为）M1-M3 + L1-L7；GPT 三轮（-X 安全值白名单、bump 两阶段 + 事务性负例）；Bugbot（裸 `-W/-X`、`--repo` 相对路径解析、事务性测试判别力）；`docs/mechanism.md`、`README.md`、`docs/DEBT.md` 白名单口径三处同步；DEBT D8/D9 销账为已实施、D10 登记部分实施。

## v1.2.0 — 2026-11-26

**响应 Issue #6（P0/P1/P2 系统性重构与修复）：聚合 CLI 收口确定性逻辑、收窄守卫误杀面、打通跨平台测试与捕获断层、瘦身 `SKILL.md` 并清零 `docs/DEBT.md` 欠账。**

**评审收敛批（2026-11-28，PR #7 复审：board #129 四家增量评审 + Cursor Bugbot 两轮；实现方 zcode）**：

- **守卫重写（`hooks/gzx-guard.py`，board #129 重写计划 v2 + dsh #3072 四条补充）**：此前五轮都是「评审报一条、在某一层加一条规则」，守卫膨胀到三套互相叠加的词分析层、每修一层就在另一层开新洞。重写后不再分析「谁执行谁」（启动器任意嵌套，位置分析无界），判定只问两个能可靠回答的问题——命令名是不是「会启动程序的类型」（shell / 解释器 / 启动器封闭清单）、命令里任何位置有没有出现官方写入器 / CLI 的名字；两条都是则每个出现处的完整路径必须精确等于官方固定位。自带词法底座（一遍扫出词与操作符，带原文位置与引号标记；引号栈区分外层引号与命令替换里另起的引号（命令替换包在双引号里时，替换内部的引号独立解析；同一层的双引号里单引号是字面；`$'…'` 里的反斜杠转义下一个字符；只有开在当前嵌套层的引号才生效，所以命令替换包在双引号里时，替换内部按未加引号规则处理引号与反斜杠，反引号里嵌的 `$()` 同样计层数）；冒号、`$`、`[` 不再切词），删除解释器选项表与词重建层。**收口**：dsh #3066 的 17 条启动器探针；Bugbot 五条（Python 选项表 ×3、`.exe` 包装器、冒号切分）；`bash -c` 载荷里的官方名；命令替换里的官方名；藏在双引号里的命令替换；参数位上的裸写入器名（实测 bash / sh 找脚本参数先看当前目录，当前目录里的同名假件会遮住 PATH 上的官方件）；命令自带 `PATH=` 前缀的裸名解析；粘连命令名 `echo$HOME`（DEBT D5 销账）；官方路径当陪衬参数不放行启动器命令块（Bugbot 4728123561 / 4728174715——官方名在固定位只证明它不是假件，不证明被执行的就是官方件）：官方件必须**紧跟启动器链**（链里只有启动器的裸名与字面赋值）才免前缀检查，前面夹着选项、选项值、别的程序或带路径的同名程序都不给豁免——按「能力」判而不按「字符」判，贴在选项上的载荷（`python3 -c'exec(open("/tmp/p").read())' <官方件>`，dsh #3075 §2）同样走不通；清单外执行器补进名单（fakeroot / unshare / flock / taskset / nsenter / runuser / sg / systemd-run / chrt / ionice、py / pythonw / pypy3），find 的每一个 `-exec` / `-execdir` / `-ok` / `-okdir` 段按执行器对待、只查紧跟旗标的那个程序，程序是启动器才查后面的参数，命令里出现可能展开成旗标的词且提到官方名时整段都查（claude #3074 §2、dsh #3075 §3、Bugbot 4728242786）。**同时解除的误伤**：`bash.exe <官方写入器>`、`FOO=bar cat <数据目录文件>`、`env <官方写入器>`、`cmd > out $ARGS`（`$` 在参数上而非写目标上）。**新增代价**（各配一对自检，逐条见 docs/mechanism.md「已知代价与边界」）：解释器 / 启动器命令里出现的官方名必须是官方位，哪怕只是数据参数（`python3 -m py_compile /x/gzx_cli.py` 被拒）；带引号的程序串里出现官方名即拒，包括官方件；参数位的裸写入器名一律拒（合法直调请写路径或用命令名位）；官方件前面不能夹选项（`python3 -W ignore '<官方 CLI>'`、`sudo -n <官方写入器>` 被保守拒，文档里的官方写法都不带选项）；xargs 命令里的官方名一律按被执行处理（`xargs grep -l gzx-append`）。
- **守卫范围门 token 化 + heredoc 正文剥离**：范围判定从原串字面改为按词（引号拼接 `~/.gan-zhong-""xue` 修复）；非官方 heredoc 剥离正文后进身份层（包装器 / 假写入器形态可达，`unparseable` 默认拒）。
- **cell 分层歧义（`gzx_cli.py`）**：同概念跨多分层时 `cell <概念>` 报歧义（退出码 25）不静默取格；`cell <概念> <分层>` 按 (概念,分层) 精确取格。
- **check-divergence 升级重建+diff**：jsonl 行与 md 格按 (概念,分层) 追加序逐位配对、逐字段比对渲染面，字段不符/缺格/孤立格均报（`cell_check` 明细），退出码 24 不变；明细到上限（10 条）后配对继续、`orphan_md_cells` 仍是真实孤立格数，并以 `mismatches_truncated` 如实标记（Bugbot 4727029068）。
- **capture `);` 粘连拆分（`hooks/gzx-capture.py`）**：全标点粘连词元按复合操作符拆分，`( cd repo && git commit ); git commit` 的外层提交不再漏捕获。
- **CLI bash 探测同口径**：`gzx_lock_append.find_git_bash()` 共享实现（固定安装位 + MINGW/MSYS 校验），CLI 自检不再可能选中 WSL bash。
- **测试基建**：两套测试输出强制 UTF-8（Windows CI 运行器 cp1252 控制台打印中文即崩的根因）；D1 测试 python3 改 bash 垫片转调真实解释器（商店版别名桩不可复制）；命令名位的裸名用例按安装态条件生效、跳过显式计（参数位的裸名不再设条件）；新增守卫字面性闸 / heredoc 剥离负例与 capture `);` 端到端例。
- **行为反例测试（`hooks/test-gzx-behavior.py`，dsh #3066 §4：别再枚举拼写）**：①词法对照表（原文 → 词 / 操作符，含全部历史出洞形态，与 shlex 互证）；②自动生成的攻击矩阵（启动器 × 路径写法 × 引号 × 前缀，5000 余条，含「陪衬官方名」族 20 条——官方路径只当参数带上、真正执行的是别的程序，每条拒绝都断言带规则名）——守卫放行的命令**真跑**，断言诱饵数据目录未被写；官方件不在 PATH / 在 PATH / 假件排在 PATH 最前 / PATH 含当前目录项四种环境逐一真跑（命令名位裸名的安装态由此在两种平台都不再跳过）；另有一组良性命令（同仓开发、find 搜索模式）断言不被误伤；③牙口自证：不带官方名的诱饵脚本必须被检出写入，五种变异（摘掉身份检查 / 启动器清单 / payload 规则 / 陪衬官方名检查 / 字面性闸）下必须变红。把旧头（a689a8c）的守卫放进去跑必红。

- **P0 聚合 CLI 与同锁双写（`skills/gan-zhong-xue/gzx_cli.py` + `gzx_lock_append.py`）**：
  - 新增 `gzx_cli.py`（`preflight` / `cell` / `save-cell` / `pending-add` / `pending-clear` / `check-divergence`），将第 -1 步多条碎命令压缩为单次 `preflight`，并在单锁 `lock_append_map_pair` 内实现 `map.jsonl` 与 `map.md` 的同锁原子追加与字段/单行校验。
  - 修复 `lock_append_commit_unique` 漏调 `_normalize_dir(gzx_dir)` 的路径一致性问题。
- **P0 守卫误杀面收窄（`hooks/gzx-guard.py`）**：
  - `PROTECTED_MARK` 从泛化 `"gan-zhong-xue"` 收窄为 `.gan-zhong-xue` 与实际 `GZX_DIR`，消除对同仓开发、`git commit` 及不含数据目录引用的 `Agent` 提示词误杀；`Write`/`Edit`/`MultiEdit` 改为判定目标文件路径 `file_path`，避免修改仓内文档被拦。
  - 放行插件官方 `gzx_cli.py`（含 `save-cell` / `pending-add` heredoc），并修复 `gzx-append.sh` heredoc 路径带引号时无法匹配的问题。
- **P1 捕获断层与跨平台测试修复**：
  - `hooks/gzx-capture.py`：`_COMMIT_OK_RE` 支持 `(root-commit)` 与 `detached HEAD`；新增 `_extract_git_contexts` 追踪命令行中的 `cd`、`env -C`、`git -C`、`--git-dir` 与 `--work-tree`，修复 `cwd != 目标仓库` 时的静默漏捕获。
  - `hooks/test-gzx-integration.py` 与 `hooks/test-gzx-invariants.py`：移除硬编码 Windows Git Bash 路径，Linux/macOS 自动使用系统 `bash`，消除集成测试在 Linux 上的 `FileNotFoundError` 崩溃并激活 Linux 下全部 Bash 写入器测试。
  - 销账 `docs/DEBT.md` D1（路径 B 放弃 `exec` 改普通调用并清理 `$TMP`）、D2（同锁双写 + `check-divergence`）、D3（引号形态成对正反断言）。
- **P2 `SKILL.md` 瘦身与分级加载**：
  - `SKILL.md` 从 ~70KB 精简至精炼运行时指令，掌舵模式走低摩擦快路径；低频分支协议（发牌门 / A/B 岔路 / 复验与 `⏸` 调度）迁至 `skills/gan-zhong-xue/references/branches.md`，冷读模板迁至 `references/subagent-prompt.md`，机制验收与边界论证迁至 `docs/mechanism.md`。

## v1.1.2 — 2026-11-21

**board #122 r8 修复批次（pi #2737/#2776 第五版定版）+ 用户 PR#4 follow-up（P1/P2）+ Bugbot 两轮五项。**

- **pending 唯一清空通道**：写入器新增 `pending-clear` 动词（锁内核截断，flock /
  python 核心 `--truncate pending` 双路径同语义；缺文件=本就为空，存在性检查
  在锁内——用户 follow-up P1 竞态收口）；append-only 资产
  （map/jsonl/candidates/audit）到不了截断分支（lock_truncate 显式拒绝 21）。
- **静态围栏**：不变量套件新增 B2（截断调用恰 1 处且仅在 lock_truncate 内）、
  B3（pending-only 守卫在位）、B1b 三条可数断言（截断重定向恰两具名站点/
  总数钉死/资产名禁入右值）；版本面单点断言三件套（七处头注==权威值）。
- **并发测试重写真跑**：worker 落临时文件（真换行）、回收 rc、先全启后统收
  （真争用）——E1 两行都在 / E2 seq 唯一连续 / E3 同 sha 零新增。
- **用户 follow-up**：P2 发布元数据同步（marketplace 1.0.8→1.1.1→1.1.2 与
  plugin.json 一致，新增双文件一致性灯）；M3 机械版端到端验收（隔离 HOME
  按文档安装→写入→读回→错误路径）。

## v1.1.1 — 2026-11-20

**board #122 评审收口：修"守卫与文档互咬"的三处断链（M1 执行位 / M2 引导豁免收紧 / M2-ext writer-heredoc）。评审带账项见 `docs/DEBT.md`（D1 tmp 泄漏、D2 双地图发散——带可执行验收，不挡合并）。**

- **M1 执行位断链**：写入器两件在 git 树中均 100644，引导安装只 `cp` 不 `chmod`；
  旧自检走 `bash` 前缀（不需要执行位）必过、正式保存按文档直执行必炸——每台
  新机的确定性断链。修复：引导块加单独一句 `chmod +x`（不得写成 `cp && chmod`，
  结构层会拒）；自检改**直执行**（`gzx-append.sh badtarget </dev/null` → rc=21
  不落盘），与正式保存同一调用形态、对真实安装位断言（旧 `GZX_DIR=$TMPD`
  临时目录口径作废——它从不触碰真实部署）。
- **M2 引导命令单句化 + 守卫收紧**（grok #2653/#2658 实跑 + dsh #2654/#2656 读码）：
  - SKILL.md 第 -1 步重写为单句命令：守卫结构层拒 `&&`/`||`/`;`/命令替换与
    `[`/`if` 段首，判空改无条件 `cat … 2>/dev/null` 由模型判；`GZX_APP=` 赋值行
    删除（受保护路径不做段首）。
  - cp/install 引导豁免收紧：旧口径「段内含 `gzx-append` 子串即豁免」可被
    `cp /tmp/gzx-append ~/.gan-zhong-xue/map.md` 一条绕过（append-only 变提示词
    可达）；新口径 = 恰 2 参 ∧ 源 basename ∈ {gzx-append.sh, gzx_lock_append.py}
    ∧ 目标 dirname 解析后 == 数据目录。
  - 写入器身份收紧：`_is_writer_token` 从 basename 相等改为**路径解析身份**
    （expanduser + shutil.which + normcase(realpath) == 数据目录/gzx-append.sh），
    `/tmp/x/gzx-append` 假绿根除。
  - py 核心部署顺带修通：旧豁免标记不含 `gzx_lock_append.py`，单句 `cp` 曾被拒。
- **M2-ext writer-heredoc 例外**：分词器把换行当独立符号（拒集含 `\n`）⇒ 文档
  教的 heredoc 多行保存命令（SKILL.md 第 3/4 步）在钩子接线后必被拦——**主写
  路径断链**（host classify 实证，此前无人测过）。守卫新增例外：整条命令 =
  「写入器路径 target <<定界符 … 定界符」形状（末行锚定）⇒ 只对首行做完整判定，
  正文按 stdin 数据处理（bash 语义下永不解释）；定界符后接命令、非写入器头的
  heredoc 照旧拒。
- **验收绑文档字节**：集成测试 G 组（G1-G7）——抽取器从 SKILL.md 逐字取第 -1 步
  命令与正式保存 heredoc 喂 `classify` 期望全 allow + 五条负向（两条 cp 绕过、
  heredoc 后接命令、旧自检整段等）必 deny；`--selftest` 同步扩容。
- **验证**：守卫 selftest（allow + deny 双侧）+ 不变量 + 集成（含 G 组）全绿，
  见 PR 描述的证据段。

## v1.1.0 — 2026-11-11

**GPT PR #4 审查收口：5×P1 + 3×P2 全部闭环——安装引导/守卫豁免/原子去重/失败提交不误记/集成测试入仓。**

- **P1-1 首次安装部署写入器**：第 -1 步引导块（`<SKILL_DIR>` 占位）从技能目录
  复制写入器两件到数据目录；守卫对 cp 写入器 / mkdir / chmod 数据目录三类
  引导操作放行（拷数据出目录仍拦）。
- **P1-2 守卫拦自家启动**：同上豁免 + selftest 增 4 allow / 1 deny。
- **P1-3 pending 直写**：第 4 步改经写入器追加，`>>` 直写违规字样移除。
- **P1-4 去重非原子**：核心新增 `lock_append_commit_unique`——去重/序号/追加
  同一临界区；capture 改调它，seq 锁内现算。
- **P1-5 失败提交记错 HEAD**：capture 以 `[分支 sha]` 成功标记为捕获前提 +
  与 rev-parse HEAD 复核；失败提交不捕获不误记。
- **P2-6 写失败反馈**：SKILL 第 3/4 步明确失败必须原样转述 stderr 状态行。
- **P2-7 审计首行竞态**：hook_alive 预置移入核心锁内（prepend_if_missing）。
- **P2-8 集成测试入仓**：`hooks/test-gzx-integration.py` 17 项——真实 git 仓库
  全链路（引导安装 / 守卫豁免与反向拦截 / 审计首行唯一 / 真提交捕获+去重+
  失败不捕 / 并发恰一行 / pending 写入器追加）。
- **模块名修正**：`gzx-lock-append.py` → `gzx_lock_append.py`（连字符不可
  import——v1.0.9 起导入一直失败、被独立部署兜底路径掩盖；GPT 审查 C 组
  审计首行缺陷的根因）。
- **跨形态目录规范化**：核心 `_normalize_dir`——POSIX python 收到 `C:\`
  盘符路径 / Windows python 收到 `/mnt|/c` 形态时自动换算（bash 写入器
  path B 实证：exec 到 WSL python3 时曾把数据写进字面量 `C:` 相对目录）。
- **验证**：集成 17 项 + 不变量 40 项 + 守卫 selftest 36 用例全过，随改两遍稳定。


## v1.0.9 — 2026-11-10

**修"数据面只有文字约束"（board thread #80 定案 D1-D7）——append-only 从模型自觉变机器不变量，hook 只做减速带+审计。**

- **写入器 `gzx-append.sh`（机制层，双宿主，D2）** —— 所有数据写入（map.md / map.jsonl / pending.md /
  candidates.jsonl / audit.jsonl）一律经写入器：代码里**只有追加分支**（'ab' 模式，无任何 'w' 路径）；
  flock(1) 写锁优先、无 flock(1) 环境（Windows Git Bash）用 python 文件锁兜底、**两者皆缺 → 拒绝写并
  报错（退出码 22），绝不静默降级**；四态退出码 0/21/22/23（成功/目标非法/锁不可用/写失败）+ stderr
  状态行；**写失败当场明说，不静默丢内容**。第 3 步两处 heredoc 从 `cat >>` 改调写入器——绕过写入器
  的直写是违规，兜底 hook 会拦。
- **兜底 hook `hooks/gzx-guard.py`（减速带+审计，D3）** —— PreToolUse（matcher 含 Agent，dsh #811②），
  判据 = **写能力指向受保护路径**（非元字符黑名单，#817/#819 判定链）：结构层（shlex punctuation_chars
  开关 + whitespace/commenters 两行修正，#829/#830）拒 `;` `&&` `||` 裸`&` `$(` 反引号 `<(` `>(` 换行
  与不可解析；重定向层看下一 token 目标（`>` `>>` `>|` `>&` `&>` `&>>` `<>` 全集，`2>&1` 数字目标放行）；
  前缀层只读白名单（裸 `python3 -c open('w')` 的唯一拦截点，#825）；参数层 find 排除集九项 + sed|perl
  前缀 `-i`（grep -i 不误伤）。**deny 与 allow 双侧审计**、审计首行 hook_alive（#811① 活体证明），
  **审计行只含元数据、绝不落命令原文**（D1）。已知残余：`cd` 过去不提名字的写法拦不住——减速带定位。
- **提交静默捕获 `hooks/gzx-capture.py`（C'，零打扰，D5）** —— PostToolUse 命中 git commit 时只往
  candidates.jsonl 追加 {sha, add, del, event, seq, ts}：**去重键 (sha,event)**（重试不双计）、**排序键 =
  seq 行序**（不用时间戳——同秒歧义，board #49 判例）、不写路径不写仓名（隐私铁则）；提醒只在下次
  skill 第 -1 步兑现。捕获与打扰解耦，"每步提醒=噪声"从根上去掉。
- **隐私铁则落 D1 可判定值域** —— 脱敏值域 = {脱敏文本(类型化占位符), 弃权串「因隐私约束未保存
  原文」}；**弃权串是允许值不是缺字段**（机械不变量放行，两套铁则不互斥）；不宣称"已脱敏⇒无敏感值"；
  禁止借 pending/audit/candidates 绕道；**优先序定案：隐私 > 机制 > 流程 > 原话保真**。
- **自检分档（D7）** —— 31 条拆为 8 条必答机械项（SKILL.md，可 grep/脚本核验）+ CHECKLIST.md 按需
  核对项；map 新格强制『先猜』字段（"跳过先猜"从不可见变可追责）；**铁律10 锚补强：锚必须与文件
  实际内容逐字比对，只验存在性 = 假保险**。
- **验收三阶段（D6，替代 pi #810 原翻转条件——原条件不可测，作废）** —— ① 安装验收（hook_alive +
  `--selftest` 双向用例 + 写入器试写）；② 运行健康度（覆盖证据/失败可发现/审计无异常，无阈值失败线）；
  ③ 拦截有效性（试验参数：窗口内拦截机会 ≥N 且误拦=0；"20%/20 会话"降为试验参数；回访率分母 =
  已展示候选 + 最小样本量）。发布默认：机制默认开 / hook 默认开可缺席 / 配额永不。
- **matcher 待验证配置（D4）** —— `hooks/matcher.json` 记录模式与可达性现状（Claude Code 可达 /
  ZCode 配置面不同待接线），**实测填表前不作任何承诺；"装上即零配置"不进 README**。
- **迁移验收（dsh #811③）** —— 不重写存量；改前基线（双宿主各自数据目录）：
  Windows `map.md=3236B sha256:9a5f53c1…`、`map.jsonl=1264B sha256:de7a1bc5…`；
  WSL `map.md=6635B sha256:8a0e841d…`、`map.jsonl=3396B sha256:6dff27b0…`。
  写入器只追加 → 改后哈希应与改前一致（test-gzx-invariants.py 断言）。
- **对评审链的两处偏离（如实记录，留板复核）** —— ① #829 §5 把无空格管道（`grep x map.md|head`）
  列 deny 用例，与其自身 §2 一手实测（punctuation 词法器下无空格也切出独立 `|`）矛盾；按机制层裁决
  走两端白名单层（两写法语义全等、无安全差），归 allow 用例；② `<>`（读写打开、不截断）#831 留白，
  本实现按保守处置纳入重定向目标检查（目标为保护路径才拒）。
- **工件锚**：基于 v1.0.8（d58560c）；新增 hooks/{gzx-guard.py, gzx-capture.py, hooks.json,
  matcher.json}、skills/gan-zhong-xue/{gzx-append.sh, CHECKLIST.md}；SKILL.md 修改面：版本头、
  隐私铁则（D1 值域）、第 -1 步（自检+台账）、第 3 步（写入器+先猜字段）、铁律10（锚比对）、
  自检（分档）、新验收节、已知局限（分档+机制层五条诚实边界）。

## v1.0.8 — 2026-10-21

**修 issue #3"委托型深渊"——"先猜"的前提（用户在场过）在委托场景塌了，先发牌、再开问。**

- **痛点（issue #3，board thread #43 四票定案：前提级缺陷）** —— 用户只下高层指令、规则/协议/
  裁决文本由 agent 之间生成（委托型深渊），用户从未见过原文。此时"先让用户产出"= 让用户猜一本
  没读过的书。真机复现：三轮两撞墙，用户原话"完全让我在乱猜啊"、自评 🔴；**仅补上三条规则原文，
  用户立即自己产出核心因果**——瓶颈是材料缺失，不是理解力（单变量干预对照）。铁律5 的搭桥是
  反应式（撞墙后接），预防（先发牌）与补救不等价。
- **主修：铁律11 + 第 2 步入口发牌门** —— 铁律11（指令形态）："委托靶，内容先行"：用户没读过
  原文的靶点，先发牌（展示+共读原文）再进入"先猜"；**发牌只给原文、不预讲因果**——讲了 = 漏答案
  （铁律3 同型）。发牌门落第 2 步入口（回合制开始前），常规/自指认两路天然同覆（第 1 步可跳、
  第 2 步不可绕）。**检测宁可问不可猜**：问用户"这些规则的原文你当时看过吗"，禁止凭"像没看过"
  自由心证（锚「明确不做」节"只摆证据让用户自判"）；委托信号（指令短+产出复杂）只是辅证。
  **隐私边界**：原文展示走铁律10 对话回答例外；地图/pending 照旧脱敏、不贴原文。
- **附带②：题面术语检查（并入发牌门，不另立机制）** —— 招②/招④ 题面里的术语要么本会话已建立、
  要么题面内自带一句定义；委托靶发牌后术语以材料原文为准。落点：第 2 步"先让用户产出"框内 +1 行。
- **附带③：协作工件靶类（最小版，拒绝类型学）** —— 第 0 步允许"无 diff 靶"：治理流程/实验设计/
  多 agent 生成的协议与裁决文本，冷读 sub-agent 输入从 diff 换成材料文本；定靶信号 +1（用户指令
  短且产出复杂，与既有委托信号同族）。不建靶类型体系、不新增入口流程。
- **验证设计（board #43 dsh 换臂修正后）** —— 发牌臂须用**用户没见过的同类委托工件**（原事故靶
  已污染：用户看过那三条规则原文，同靶重跑排除不了记忆效应）；对照臂不发牌。判据不变：首轮产出
  指涉材料 vs 凭空猜。
- **自检 +2**（发牌门、题面术语）；已知局限 +1（"只给原文"靠文字约束，弱模型可能把发牌做成
  倒瀑布讲解——与 B 类考官腔同型，管得住意图管不住执行）。
- **工件锚**：本版基于 v1.0.7（62d3d2d，574 行）之上，净增约 40 行；修改面：铁律11（铁律10 后）、
  第 0 步协作工件靶块（委托信号后）、第 2 步发牌门（议程图展示后、回合制开始前）、题面术语行
  （"先让用户产出"框内）、自检 2 条、已知局限 1 条。

## v1.0.7 — 2026-09-12

**修 issue #2"越问不懂的点愈多"——补全学习边界（Learning Boundary）。**

- **痛点（issue #2，真实问题来源）** —— 完全不懂 C++ 的用户挖一个改动，前置递归展开：架构 → 模板 →
  基本语法 → 指针 → ……越问越多、陌生名词越滚越多。**我们把这个问题解释为**：skill 缺少明确的
  学习边界——A 类前置缺口只有一路（插进图挖），没区分"深入会改变对当前靶解释的前置"和"不会改变的
  外部前置"，后者挖进图等于递归展开整门语言（**注：这是设计者对 issue #2 的解释，尚待真实 episode
  验证，不是实验结论**）。
- **修法：A 类岔路加第二判，前置分两路** —— 主判 = **两步测试，缺一不可**：① **最小语义测试**
  （只掌握这个概念的浅层语义一句话，能不能继续解释当前靶的行为/设计？）② **边际改变测试**（继续深入它，
  还会改变对**当前靶这几行代码**的解释吗？——按严判，防"深入 TLS/TCP 都算改变解释"的万能化）。
  **①能 且 ②不会 → 外部前置；①不能 或 ②会 → 靶内前置**。（"是不是通用语言基础"只是快速启发、
  不是判据——若本次 commit 本身是关于 `delete p`/所有权转移的，pointer 就是主线核心，是基础也不放行）
  - **靶内前置** → 进图挖（原路保留，含插一挖一 + 连锁封顶）；
  - **外部前置** → **搭桥放行**：一句话搭出当前级够用的最小理解，**主线立刻继续**；map 追加 ⏸外部前置
    格；指路但不强制（教材/课程系统都行，现在或以后随用户）。
  - **关键设计：搭桥式而非暂停式**。不是"停下来去上课、学完回来再继续"——那是把心流断在墙上；
    是铁律5 的"接住"：托过去，主线不断。外部补课是异步的、可选的。
- **⏸外部前置格（map 新增状态，必填"关联靶（靶ID）"+"关联节点"两字段）**：一条**关系记录**（概念×靶），
  不是概念状态——同一概念可对不同靶产生多条 ⏸，同概念同靶再撞上也可追加，历史只增不改。**调度检索顺序：
  先按当前靶筛"靶 ID"一致的 ⏸ 记录、再处理概念，绝不由概念反查 ⏸**（append-only 下同概念多条记录指向
  不同主线，由概念反查 = 把关系记录当回概念属性）。**持久靶 ID（让"字面对应"机器可执行）**：第0步定靶时
  生成 3-5 词 kebab-case 短标识（如 `dma-buffer-ownership`，抽象脱敏）——叫"持久"不叫"稳定"：可靠性
  只来自"一旦创建、后续复用"，不来自"同输入必出同 ID"。**复用只有两条路：用户明确指认（列已有靶 ID 让
  用户选）、或当前会话明确继承上一轮靶；否则生成新 ID，绝不因"语义相近"自动复用**（那是 ≈ 换马甲）。
  **关联节点引用议程图节点 ID/短标题，但它是定位锚不是"查表即恢复"**——当轮议程图不持久化，跨 session
  恢复仍需依据当前源码与议程重建上下文。**搭桥边界**：桥只搭一般概念语义；涉及当前代码具体行为/所有权/
  生命周期/控制流的事实，仍受铁律10 约束（先读源码、带路径行号）。无验证题、
  **永不复验内容本身**；靶 ID 命中 → 回"关联节点"的当初卡点继续，**原卡点是默认复验点、以"能否支撑
  当前靶"为限，不是充分复验**（验证形式=主线那级的预测题，考靶不考课）。用户**明确换靶**（"我要学 X"）
  → 忽略 ⏸、按全新主靶开梯子；**单纯问"X 是什么？"不构成换靶**（仍按 A 类前置走第二判，否则 issue #2
  复发）。防的滑坡：考外部概念→变课程系统；⏸拦换靶/概念反查→关系标签变概念属性。
- **外部前置是关系标签、不是概念属性（数据结构与检索都实现了）**：pointer 对"理解这次改动"是外部
  前置，对用户明确换靶"我要学 pointer"就是主靶——标签随靶失效；靠"关联靶/关联节点"字段 + 先靶后
  概念的调度落地，不停留在文字原则。
- **学习边界 = 二维**：纵向"别钻到晶体管"（v1.0.4 老原则，管深度）+ 横向"别追到整个语言体系"
  （v1.0.7 补，管广度）。靶外知识无论多基础，只给当前级所需的最小桥接、不展开其自身知识树。
- **examples/real-round-1.md 模板升级**：加"岔路记录"字段（前置概念清单、两步测试怎么判的、何时失控、
  外部补课回来主线还卡不卡）。**issue #2 是本次设计的真实问题来源；该机制尚待真实 episode 验证——
  实录未填入前模板保持占位，绝不伪造实证案例。**
- **自检 +1 条**（外部前置搭桥放行，含靶ID/两步测试四失败模式）。**机制变化约 62 行**（不含版本标注/header）——v1.0.7 的边界就是不借机建大：不加
  Learning Episode schema、不做课程集成、不动验证框架；下一个版本该做的是用 3-5 个真实 episode
  验证"搭桥放行是否既止住发散、又不降理解深度"——重点盯五个对抗场景：真外部前置该放行、
  伪装成基础的核心机制（delete p 里的 pointer）不该放行、同概念多 ⏸ 只命中当前靶、明确换靶不被旧 ⏸ 拦、
  **同靶跨 session 但用户没指认（E：预期 = 绝不静默复用——新建 ID、或问用户"是不是某个已有靶"，二选一都对，静默语义复用 = 失败）**。

## v1.0.6 — 2026-08-10

**真机实证版：修"代码断言可信度"——这是 skill 迄今最严重的问题。**

- **痛点（真机实证，用户当场拆穿）** —— 主 agent 没有读过对应源文件行，凭通用内核知识推演
  "代码怎么工作"，包装成"基于真实代码"，还写进了文档。用户追问细节时兜圈子、换比喻、反复出题，
  直到用户说"你根本没读过代码？刚才都在乱猜骗我？"才被拆穿。浪费大量 token，严重破坏学习体验——
  **学习体验的根基是"AI 说的代码事实是真的"，这条破了，整个 skill 的信任就塌了**。
- **新增铁律10（代码断言铁律）**：**全程适用**（含掌舵模式与所有步骤，不限于第 2 步——掌舵模式
  才是最容易现场虚构代码的主战场）——任何关于"代码怎么工作"的断言，主 agent 必须在回答前读过
  对应的源文件行，回答中给出文件路径+行号，并**引用源码原文做秒验锚**（捏造的行号要跳转文件
  才能发现，捏造的原文一眼假；太长引关键片段、别整块贴，守铁律1）。不能从冷读 sub-agent 的
  下潜梯子里引用代码事实而不验证——冷读 sub-agent 只负责画图出题，**代码事实的核实责任在
  主 agent 身上**。没读过就说六个字："让我去读代码"，说完**立刻去读**，读完带路径+行号+原文
  回来，**仍守铁律1 的节奏**（先展示读过的证据、停下等用户回应，再继续"先产出后揭示"——
  "立刻去读"是消除等待，不是把后面的节奏也省了）。这是比"倒瀑布"更根本的失败模式：倒瀑布
  只是信息密度问题，代码虚构是**事实层面撒谎**。
- **隐私边界（与铁律10 同时落地）**：路径+行号+源码原文只出现在对话回答里（实时交互、不持久化，
  不属于隐私铁则的「地图/pending/总结/报告」范畴）；路径优先用项目相对路径；原文若含密钥/内部
  路径等具体值，对话里也用抽象占位符替换；写地图/pending 时一律不贴原文，按隐私铁则完全脱敏。
  隐私铁则同步补了对话回答例外交叉引用。
- **自检 + 已知局限**：自检清单加"代码断言"项（28 条：v1.0.5 新增 12、v1.0.6 新增 1）；
  已知局限诚实交代——本条与其他所有铁律一样均为文字约束，管得住意图、管不住模型执行
  （模型天然分不清"通用知识推演"和"读过具体文件"），最后防线只剩用户拆穿——引用原文后
  拆穿成本已从"跳转文件核对行号"降到"扫一眼"，但仍不是零成本。
- **第二轮 review 硬化（合并前）**：
  - **读期间排他性硬约束**——"立刻去读"补负向条款：读期间不能推进下一个节点、不能基于通用
    知识/猜测作答、不能跳过，必须等 Read/Grep 拿到真实证据才能接着回答（堵"边说去读边兜圈子、
    结果混进去"的真机绕行路径）
  - **证据只在揭示步展示**——钉死时序：用户先产出（铁律2），揭示时给路径+行号+原文片段，
    给完停下（铁律1）；消除"先亮证据再走先产出后揭示"的泄底读法
  - **绝对路径兜底策略**——公司内部绝对路径默认抽象描述，仅用户明确要求跳转/复制才展示，
    并提醒不外传（防止"优先相对路径"被读成"贴绝对路径也合规"）
  - **占位符标注**——[密钥]/[内部路径] 等标注让用户知道是脱敏不是引用错误
  - **隐私例外排除声明**——对话回答例外仅适用主 agent 自己 Read/Grep 后的引用；冷读 sub-agent
    输出仍绝对禁止带具体值（防弱模型把例外读成"对话里什么来源都能带"）
  - **梯子注释补全**——"3-6 级 why 台阶 → 底部可迁移定律 + 底部验证题"（铁律10 与自检项同步），
    点明梯子底部（定律+验证题）正是 sub-agent 推演最易出错、最需回源验证的部分
  - **版本号**：`.claude-plugin/plugin.json` + `marketplace.json` 1.0.5 → 1.0.6

## v1.0.5 — 2026-08-03

深度 & 心流 + 一条诚实修正。针对两个用户实测痛点，经三轮独立 review 后硬化。

- **痛点1（挖得不够深）** —— v1.0.4 修了结构、没修裁判。v1.0.5：第1步 sub-agent 为每节点多产出一道**底部验证题**（换领域迁移题，答案禁入梯子）；第2步到底判据从"模型读三面红旗"升级为"**用户答底部验证题**"。**诚实上限**：裁判链未真正终结——题是 sub-agent 出的，题软则裁判失灵；这把"裁判可靠性"从"读旗"挪到"出题质量"，没消灭问题、换了位置。
- **痛点2（边挖边冒新问题）** —— v1.0.4 第4步只管"被打断去干活"。v1.0.5 第2步加**接岔路分支**：A 类【前置缺口】→ 插回图当新前置节点（**插一挖一 + 连锁封顶 2/轮** 防发散）；B 类【换场好奇】→ **不丢 pending、当场升级为迁移题考**（这正是痛点1底部验证题、用户自己送上门的版本——统一机制，见 design.md）。B 类补红线：**接住好奇在前、递题在后 + 低信任给脚手架**，防考官腔。
- **新增铁律9（详略得当）**：详略由用户产出质量驱动。**硬约束**：略某级 ≠ 判节点掌握（节点到底仍只由底部验证题决定）；主节点略只准发生在验证题答出后；**略 ≠ 收尾**（防和铁律8打架）。"详"是块厚不是块多——仍一块一停。
- **自指认路径补丁**：用户自指认靶点时，底部验证题**仍强制开 sub-agent 出**（主模型是出题禁区，防漏答案）。
- **增强（验证题入地图）**：底部验证题入地图字段（md + jsonl），第-1步跨天复验复用同一道题。**代价**：破坏了"只动协议不动存储"的承诺——第3步写入格式加了字段。但 **append-only 铁则不破**（仍纯 `>>`，不覆盖/不删）；旧条目无此字段向后兼容（第-1步读到无字段就退回旧行为）。
- **复验取题 + 引号防线（修取题缺陷 + 主路径失效率）**：① 第-1步复验取题定义**三段决策序列**（jsonl 行可解析→取；新格但行坏→md 定位取；旧格/都没有→临时出题）。v1.0.4 无验证题字段、复验时临时出题；v1.0.5 新增字段后，草案期全文件 grep 取题会命中所有格子且 `-A 1` 取错行——定稿禁绝，三段序列一次定义对。② **验证题字段引号防线**：题面单行写、英文双引号转义或换中文引号、**写入前自查**（扫一眼值里有无裸英文双引号——不是写入后 grep，grep 只证行里有字样、证不了可解析，是空转自检，已删）。否则验证题（引号率最高的长文本）写坏 jsonl 行，复验主路径名存实亡。
- **B 类选题顺序 + 两题衔接**：用户场景≈预生成题用预生成题、不一致用用户自己的题（不算主模型现编），但**到底判据仍只认预生成题**（用户题答出 ≠ 到底）。两道都考时，**两题之间措辞自然过渡**（"你问的正是这条定律的另一面"），预生成题答不出回梯子时接住（铁律5），防"答了两道还往下挖"的连环考试感。
- **sub-agent 出题后自核**：题与梯子逐句比对，挡换皮复述题——仍是自证，诚实交代只挡最弱的题。
- **铁律9"详"措辞**：防被读成"一次讲三段"（=倒瀑布），点明"详是块厚不是块多、仍一块一停"。

- **自检**：v1.0.5 新增 12 条（客观到底裁判、接岔路、详略、验证题来源、图膨胀收敛、B类次序、略≠收尾、验证题入地图、B类选题顺序、复验取题三段序列、验证题引号防线、B类两题衔接），自检总条数 27。**新增负担诚实交代**：见已知局限"自检清单膨胀"，趋势上未来分档（必答关键项 vs 可选核对项），这版不修。

- **局限段重写**：把"裁判链未终结"钉为头条；新增图膨胀硬约束是经验值、B 类考官腔是第一翻车点、自检膨胀、自核仍是自证、引号防线压不根治等诚实交代。

**数据安全铁则未变**（map 仍纯 `>>`、append-only）；**存储格式有变**（第3步加"验证题"字段，向后兼容）。**仍是 n=1**：新机制 + 增强全是设计推演、零真人跑过——独立测试更紧迫。

## v1.0.4 — 2026-07-24

Depth: fix "digs too shallow — asks 2-3 questions then wraps up." Field report: a subsystem-level goal ("how is this kernel repo selected & built, which .bb/config files are involved, what's the principle") got compressed into one point and closed after three questions.

- **Root cause (structural, not laziness)**: the lesson had only a *one-point* shape. (a) The cold-read sub-agent returned "one point + one apex principle + one question" — a flat structure that can only grow a ~3-question lesson; the depth ceiling was welded in before digging started. (b) Termination was "user restates the principle" — stops at the first sign of satisfaction, the shallowest layer. (c) Success was defined as "even one point," making the pass-bar the target. (d) No depth floor; "少就是多" was over-applied — the model read "small blocks" (right) as "few blocks" (wrong) and retreated into early wrap-up.
- **Fix (borrows gstack's PLAN≠EXECUTE / anti-skip / push-twice / explicit depth criteria)**:
  - **第1步 sub-agent now returns an agenda graph + per-node descent ladder**, not one point. The graph is a concept-dependency decomposition sized to the target (2-3 nodes for a narrow question, 6-10 for a subsystem goal); each node carries a 3-6 rung "why" ladder down to a **cross-domain transferable law**. A subsystem learning goal is now a legal target that gets a graph, not a single point.
  - **第2步 walks the graph node-by-node**; each node has a bedrock gate (3 red flags: still reciting what-the-code-did / principle only fits this code / user hasn't been surprised) and must push ≥1 layer past the first "got it."
  - **Termination = every agenda node dug-to-bedrock OR explicitly dropped by the user** (no silent skip); "done" = the user can **transfer** the law to a different domain, not restate it.
  - **New iron law 8** (depth floor + anti-early-exit); "少就是多" scoped to *block size*, not *lesson depth*.
  - **Success redefined**: one genuine insight = pass-bar; a transferable law + full agenda coverage = target.
  - **Release valve preserved**: user can tap out → unfinished nodes go to `pending.md`; trust-gate (iron law 7) still prevents over-pushing. Anti-skip targets *AI silently omitting*, never *the user choosing to stop*.
- **No data-safety change**: 第3步 map write path untouched — still append-only (`>>`), never overwrite.
- **Honest ceiling**: depth now depends on (a) the model being strong enough to run the fuller protocol and (b) the sub-agent producing a good graph; still n=1 (author-validated), independent testers remain the missing experiment.

## v1.0.3 — 2026-07-08

Perf: bound 第-1步 read cost — stop catting the bulky `map.md` every run.

- **Problem**: 第-1步 cat'd BOTH `map.md` (rich, bulky) and `map.jsonl` every run. Both grow unboundedly (append-only) → at hundreds of rounds, each skill-run dumped tens of thousands of tokens; `map.md` is the dominant cost.
- **Fix**: 第-1步 now cats only the thin index `map.jsonl` each run (enough for hit-detection + 复验 scheduling). `map.md` is read **on-demand** — grep just the cell being worked (e.g., `grep -A 8 "^## <概念>" map.md`), never wholesale. Cuts per-run variable cost ~60-70% (drops the bulky md).
- **Legacy fallback**: if jsonl is empty but md has content (Sonnet-style md-only case), it cats md each run until the first jsonl line is written. Once jsonl is non-empty, legacy md-only cells aren't auto-surfaced (data not lost — still in md, grep if needed); going forward all cells go to jsonl.
- **No data-safety change**: still append-only; this is a read-strategy change only — writes untouched.
- **Honest ceiling**: thin jsonl still grows linearly; at thousands of rounds it'd need selective read (sample 复验-due + recent) or archival. Deferred (少就是多; revisit when a real map gets huge).

## v1.0.2 — 2026-07-08

Fix: map data integrity — **append-only, never overwrite**. (Supersedes an earlier "jsonl-single-truth + regenerate md" draft, which risked losing md detail on regeneration and depended on python3.)

- **Root cause of the loss report**: a weaker model (Sonnet 4.6) wrote only `map.md` and skipped `map.jsonl`; the skill judged "empty" by `map.md`, so a cleared `map.md` looked like total loss.
- **New invariant — append-only (scoped to the permanent record)**: every write to `map.md` / `map.jsonl` is `>>`; never `>` / `open('w')` / `rm` / overwrite on those two. They only grow, so the skill itself can never destroy existing map data — an upgrade can't break records via the skill. (`pending.md` is a transient todo: added via `>>`; cleared only on explicit user confirmation, touching only pending — never the map.)
- **Both files first-class & append-only**: `map.md` = rich content (detail lives here, accumulates); `map.jsonl` = structured index (for cross-time 复验 scheduling). Neither is a derived view of the other → no regeneration → **no detail loss**.
- **第-1 步 reads BOTH** (tolerant of missing/empty/malformed; "empty" only when both empty). When `map.jsonl` is empty but `map.md` has content (Sonnet case), it **reads md — does NOT migrate or parse it lossy-ly**; jsonl is built going forward.
- **复验 = append a new round** (md entry + jsonl line); old entries kept as history; 第-1 步 dedups by 概念 (latest 上次复验 wins).
- **Drops the render script + python3 dependency** (was a forward-compat hazard + fragility). Pure bash now.
- **Security**: quoted, collision-resistant heredocs (`<<'GZX_JSONL_EOF'`/`<<'GZX_MD_EOF'`) → model-filled values can't inject shell (only residual risk: a value reproducing the long delimiter → heredoc ends early; near-zero, and affects only the new entry, never existing data); `chmod 700` on the data dir; all-local (no network); privacy 脱敏 rule preserved.
- **Compat**: backward — reads any existing state (md-only / jsonl-only / both / empty) without writing; forward — tolerates unknown jsonl fields (future versions may add), no rigid schema/script to break.

## v1.0.1 — 2026-07-07

Docs: clarify how to trigger the skill (no code/behavior change).

- Three-tier trigger guidance in README (zh/en): `/gan-zhong-xue` (most reliable) > specific phrase > vague.
- Note that `/干中学` is NOT a command — the skill name is ASCII `gan-zhong-xue`; say "干中学", don't type `/干中学`.
- SKILL.md description: add 掌舵 (mid-task) trigger phrases (「等等这步我没懂」/「为什么这么改」) for more reliable auto-triggering.
- docs/design.md: trigger section updated to match.

## v1.0.0 — 2026-07-06

First public release.

- Turn-based "guess → reveal → principle" loop, two modes: 掌舵 (steer mid-task) / 学习 (review after commit).
- Cold-read sub-agent to avoid answer-leak and author blind spots.
- Cross-session knowledge map at `~/.gan-zhong-xue/` (`map.md` + `map.jsonl`) with
  待复验 status — today's 🟢 means "understood today", not "truly understood".
- Privacy-first: no concrete values (chip models, registers, IPs, company names)
  ever written to map/pending/reports; fully local.
- Bilingual-friendly: skill body in Chinese, English trigger aliases, output follows
  the user's language.
- Honest limitation: all "it works" evidence is n=1 (designer-tested). Needs
  independent testers — that's the whole reason for this release.
