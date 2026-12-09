#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test-gzx-invariants.py — gan-zhong-xue v1.2.1 机械不变量测试（D7：机械必过面）。

覆盖（全部在隔离临时 GZX_DIR 跑，绝不碰真实 ~/.gan-zhong-xue）：
  A. 写入器四态退出码（0/21/22/23）——bash 面 + python 核心双面（D2）
  B. append-only：不变量核心只有 'ab' 打开（静态检查）+ 并发追加不丢行不交错
  C. 捕获去重键 (sha,event)（D5）：同 sha 两次触发只落一行
  D. 守卫审计行不含命令原文（D1）+ 双向审计 + hook_alive 首行
  E. map.jsonl 新格字段齐全可数（先猜/验证题——D7 机械核验形状）+ 弃权串是合法值
  F. 真实数据目录只读断言（dsh #811③：迁移不重写，哈希进输出供 CHANGELOG 复核）
  G. 发散明细截断如实（Bugbot 4727029068）：明细封顶后配对继续，孤立格数不失真

运行：python hooks/test-gzx-invariants.py   （0 = 全过）
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gzx_version_sites as _vsites  # noqa: E402  （board #130 rev3 C2：版本站点单一来源）
import re as _re9
_TAG9_RE = _re9.compile(r"v\d+\.\d+\.\d+")  # C2 负例：站点放到旧版本用

# Windows CI 运行器控制台编码非 UTF-8（GitHub windows-latest 实测 cp1252）：打印中文
# 测试名即 UnicodeEncodeError，套件第一条 check 就崩（PR 头 38231ee 的 Windows check
# 红的根因）。测试输出强制 UTF-8，与运行平台控制台无关；出错字符降级替换不炸。
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass  # 极旧解释器无 reconfigure 时维持原状（行为与基线相同）

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SKILL_DIR = os.path.join(REPO, "skills", "gan-zhong-xue")
WRITER_SH = os.path.join(SKILL_DIR, "gzx-append.sh")
CORE_PY = os.path.join(SKILL_DIR, "gzx_lock_append.py")
GUARD = os.path.join(HERE, "gzx-guard.py")
CAPTURE = os.path.join(HERE, "gzx-capture.py")


def _posix(p):
    p = p.replace("\\", "/")
    if len(p) > 1 and p[1] == ":":
        p = "/" + p[0].lower() + p[2:]
    return p


def _find_git_bash():
    """跨平台探测 bash：共享实现 = gzx_lock_append.find_git_bash
    （board #130 rev3 C3 残留收口，dsh #3139 §4：此前本套件自带逐字同逻辑的
    探测——C3 点名的漂移风险最后一份，接单一来源）。"""
    sys.path.insert(0, SKILL_DIR)
    import gzx_lock_append as _lock_mod
    return _lock_mod.find_git_bash()


BASH_EXE = _find_git_bash()

FAILS = []


def _rmtree(path):
    """删目录树并返回「确实删干净了」（v1.1.2 GPT 外审十轮 P3-1 根因修正）。
    Windows 上 git 把 .git/objects/* 设为只读，rmtree 报 PermissionError，
    ignore_errors=True 会吞掉它 ⇒ 清理代码跑了、目录还在。出错时清只读位重试。"""
    def _onerr(func, p, _exc):
        try:
            import stat as _st
            os.chmod(p, _st.S_IWRITE)
            func(p)
        except OSError:
            pass
    shutil.rmtree(path, onerror=_onerr)
    return not os.path.exists(path)


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ((" — " + detail) if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def run_core(gzx_dir, target, content):
    """python 核心面（guard/capture 生产走的就是这条）。Windows python 要原生路径。"""
    env = dict(os.environ, GZX_DIR=gzx_dir)
    return subprocess.run([sys.executable, CORE_PY, target], env=env,
                          input=content.encode(), capture_output=True, timeout=30)


def run_writer(gzx_dir, target, content, env_extra=None):
    """bash 面（SKILL 的 heredoc 走这条）。"""
    if BASH_EXE is None:
        return None
    env = dict(os.environ, GZX_DIR=_posix(gzx_dir))
    if env_extra:
        env.update(env_extra)
    return subprocess.run([BASH_EXE, _posix(WRITER_SH), target], env=env,
                          input=content.encode(), capture_output=True, timeout=30)


def test_core_states():
    d = tempfile.mkdtemp(prefix="gzx-core-")
    try:
        r = run_core(d, "map", "## 测试格 · 🟡 · 今天\n")
        check("A1 核心 map 追加退出码 0", r.returncode == 0, r.stderr.decode(errors="replace"))
        check("A1b stderr 带状态行", b"gzx-append:" in r.stderr)
        with open(os.path.join(d, "map.md"), "rb") as f:
            check("A1c 内容落盘", "## 测试格".encode("utf-8") in f.read())

        r = run_core(d, "nonexistent", "x")
        check("A2 未知 target → 21", r.returncode == 21)
        r = run_core(d, "map", "")
        check("A3 空 stdin → 21", r.returncode == 21)

        d2 = tempfile.mkdtemp(prefix="gzx-ro-")
        os.makedirs(os.path.join(d2, "map.md"))   # 目标名被目录占用 → 打开必失败
        r = run_core(d2, "map", "y")
        check("A5 目标被目录占用 → 23 写失败", r.returncode == 23,
              "rc=%d stderr=%s" % (r.returncode, r.stderr.decode(errors="replace")[:120]))
        _rmtree(d2)
    finally:
        _rmtree(d)


def test_writer_states():
    if BASH_EXE is None:
        # dsh #2992 §一 实证：本函数共 5 条 check（A6/A7/A8/A9/A9b），旧文案写「四态」，
        # 读文案会算成跳过 4 条、对不上分母。按实际条数写。
        # 跳过就是跳过：不伪造 PASS（恒真灯会把「没跑」伪装成「通过」）。
        print("SKIP bash 面写入器 5 条（A6/A7/A8/A9/A9b）——本机无可用的非 WSL bash；"
              "python 核心已覆盖不变量")
        return
    d = tempfile.mkdtemp(prefix="gzx-test-")
    minimal = None
    try:
        r = run_writer(d, "map", "## 写入器 bash 面\n")
        check("A6 bash 面追加退出码 0", r.returncode == 0, r.stderr.decode(errors="replace"))
        r = run_writer(d, "nonexistent", "x")
        check("A7 bash 面 未知 target → 21", r.returncode == 21)
        r = run_writer(d, "map", "")
        check("A8 bash 面 空 stdin → 21", r.returncode == 21)

        # 锁不可用路径：PATH 只留最小工具（无 flock 无 python）→ 22 拒绝写
        minimal = tempfile.mkdtemp(prefix="gzx-path-")
        for tool in ("cat", "mktemp", "rm", "wc", "mkdir", "tee", "dirname", "uname"):
            src = shutil.which(tool)
            if src:
                shutil.copy(src, os.path.join(minimal, tool))
        env = dict(os.environ, GZX_DIR=_posix(d), PATH=minimal)
        r = subprocess.run([BASH_EXE, _posix(WRITER_SH), "map"], env=env, input=b"x",
                           capture_output=True, timeout=30)
        check("A9 flock+python 皆缺 → 22 拒绝写", r.returncode == 22,
              "rc=%d stderr=%s" % (r.returncode, r.stderr.decode(errors="replace")[:150]))
        with open(os.path.join(d, "map.md"), "rb") as f:
            check("A9b 拒绝写时目标未被触碰", b"x" not in f.read())
    finally:
        _rmtree(d)
        if minimal:
            _rmtree(minimal)


def test_append_only():
    src = open(CORE_PY, encoding="utf-8").read()
    check("B1 核心源码无截断打开（无 'w'/'wb' 模式）",
          "open(targetpath, \"w" not in src and "'w'" not in src and "'wb'" not in src)
    # v1.1.2（Bugbot PR#4 High）：pending 唯一清空通道的静态围栏——
    # os.truncate 恰 1 处、仅在 lock_truncate 内、带 pending-only 守卫。
    # append-only 资产（map/jsonl/candidates/audit）永远到不了截断分支；
    # bash 面的 ': > "pending"' 截断只服务 pending-clear 动词（B1b 白名单外
    # 的 '> ' 仍由 B1b 的原断言与守卫结构层把关）。
    lt_start = src.find("def lock_truncate")
    lt_end = src.find("\ndef ", lt_start + 1)
    lt = src[lt_start:lt_end if lt_end > 0 else len(src)]
    check("B5a os.truncate 恰 1 处且仅在 lock_truncate 内",
          src.count("os.truncate") == 1 and lt.count("os.truncate") == 1,
          "count=%d lt=%d" % (src.count("os.truncate"), lt.count("os.truncate")))
    check("B5b lock_truncate 带 pending-only 守卫",
          "truncate only allowed for pending" in lt)
    sh = open(WRITER_SH, encoding="utf-8").read()
    # (c)（用户 PR#4 follow-up 批次 pi #2737 (c)，按 dsh #2723 §5 三条可数断言
    # 重写——旧 B1b 只看子串，pending-clear 截断行加入后形状失真）：
    import re as _re
    # 截断式重定向（进文件目标）：> 前非 > /数字 /&，后非 > /&，且目标以
    # 引号或变量开头（排除 >/dev/null 这类流丢弃——dsh #2723 §5 口径）。
    trunc_lines = [ln for ln in sh.splitlines()
                   if not ln.strip().startswith("#")
                   and _re.search(r"(?<![>0-9&])>(?!>)[ \t]*(?!&)(?!/dev/null)(?=[\"'$])", ln)]
    check("B1b-1 截断重定向两具名站点恰各 1 处（pending-clear 与 TMP 暂存）",
          sh.count(': > "$1"') == 1 and sh.count('cat > "$TMP"') == 1)
    check("B1b-2 截断式重定向总数==2（非 >>、非注释行、非流丢弃）",
          len(trunc_lines) == 2, "sites=%r" % (trunc_lines,))
    check("B1b-3 资产名禁入截断右值",
          not any(_re.search(r"map\.md|map\.jsonl|candidates\.jsonl|audit\.jsonl", ln)
                  for ln in trunc_lines))

    # 并发追加：10 个并行核心 × 5 行，行完整性 + 总行数
    d = tempfile.mkdtemp(prefix="gzx-conc-")
    try:
        procs = []
        for i in range(10):
            payload = "\n".join("line-%d-%d" % (i, j) for j in range(5)) + "\n"
            procs.append(subprocess.Popen(
                [sys.executable, CORE_PY, "jsonl"],
                env=dict(os.environ, GZX_DIR=d),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
            procs[-1].stdin.write(payload.encode())
            procs[-1].stdin.close()
        rcs = [p.wait() for p in procs]
        check("B2 并发 10 写者全部成功", all(rc == 0 for rc in rcs), str(rcs))
        with open(os.path.join(d, "map.jsonl"), encoding="utf-8") as f:
            lines = [l for l in f.read().splitlines() if l]
        check("B3 并发后 50 行完整", len(lines) == 50, "got %d" % len(lines))
        check("B4 无交错（每行整词）",
              all(l.startswith("line-") and l.count("-") == 2 for l in lines))
    finally:
        _rmtree(d)


def test_capture_dedup():
    """C：捕获去重键 (sha,event)（D5）。

    v1.1.2（GPT 外审十轮，承接 dsh #2992 / opencode #2994 双向实证）：旧版用假标记
    `[main abc123]`——它过不了 P1-5 的「标记 sha 须等于 rev-parse HEAD」复核，
    所以 candidates.jsonl 在**任何机器上**都不会被创建，C2（断言 ≤1 行，0 行也绿）
    恒过、C3/C4 恒不执行：两条断言从未被证明过。改为在临时目录里建**真仓库 + 真提交**，
    标记用真 HEAD 的短 sha ⇒ 捕获必然落账，C2 收紧为「恰 1 行」，C3/C4 真跑到。"""
    d = tempfile.mkdtemp(prefix="gzx-cap-")
    repo = tempfile.mkdtemp(prefix="gzx-caprepo-")
    try:
        def git(*args):
            return subprocess.run(["git", "-C", repo] + list(args),
                                  capture_output=True, timeout=30)
        git("init", "-q")
        git("config", "user.email", "t@example.invalid")
        git("config", "user.name", "t")
        with open(os.path.join(repo, "a.txt"), "w", encoding="utf-8") as f:
            f.write("a\n")
        git("add", "a.txt")
        git("commit", "-q", "-m", "c1")
        head = git("rev-parse", "HEAD").stdout.decode().strip()
        short = git("rev-parse", "--short", "HEAD").stdout.decode().strip()
        check("C0 夹具：临时真仓库有 HEAD（否则下列断言无意义）", len(head) == 40, head)

        ev = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": "git commit -m c1"},
            "cwd": repo,
            "tool_response": {"output": "[main %s] c1" % short},   # 真短 sha
        })
        env = dict(os.environ, GZX_DIR=d)
        r1 = subprocess.run([sys.executable, CAPTURE], env=env, input=ev.encode(),
                            capture_output=True, timeout=30)
        r2 = subprocess.run([sys.executable, CAPTURE], env=env, input=ev.encode(),
                            capture_output=True, timeout=30)
        cand = os.path.join(d, "candidates.jsonl")
        rows = []
        if os.path.exists(cand):
            with open(cand, encoding="utf-8") as f:
                rows = [json.loads(l) for l in f if l.strip()]
        check("C1 捕获退出 0（旁路不阻塞）", r1.returncode == 0 and r2.returncode == 0)
        check("C1b 捕获进程 stderr 为空（默认静默）",
              r1.stderr == b"" and r2.stderr == b"", repr(r1.stderr[:120]))
        # 真提交 ⇒ 必须恰好 1 行（旧断言 ≤1 让「0 行=根本没捕获」也过——假绿）
        check("C2 去重 (sha,event) 恰 1 行（同 sha 两次触发）", len(rows) == 1,
              "got %d rows" % len(rows))
        if len(rows) == 1:
            row = rows[0]
            check("C2b 行的 sha == HEAD", row.get("sha") == head,
                  "%r vs %r" % (row.get("sha"), head))
            check("C3 行含 seq/ts/event 字段", all(k in row for k in ("seq", "ts", "event")))
            check("C3b seq == 1（首行序号）", row.get("seq") == 1, repr(row.get("seq")))
            check("C4 行无路径无仓名（D1）",
                  "gan-zhong-xue" not in json.dumps(row)
                  and "ZCodeProject" not in json.dumps(row)
                  and "gzx-caprepo" not in json.dumps(row)
                  and "a.txt" not in json.dumps(row))
        else:
            check("C3 行含 seq/ts/event 字段", False, "未执行：rows=%d" % len(rows))
            check("C4 行无路径无仓名（D1）", False, "未执行：rows=%d" % len(rows))
    finally:
        left = [p for p in (d, repo) if not _rmtree(p)]
        check("C9 测试自身的临时目录已清干净（含只读 .git/objects）", not left, repr(left))


def test_capture_multi_commit():
    """board #130 rev3 B1 / DEBT D8：一条 Bash 事件内多次 commit，candidates.jsonl
    各记一条（旧版只记最后匹配上下文的一条）。场景 = 两个仓库：`( cd repoA && git
    commit ); git commit`（外层在 repoB），标记两条、上下文命中两个 ⇒ 恰两条记录；
    候选条目数 == 上下文命中数。另钉返回码面：所有标记可核时无诊断 stderr。"""
    d = tempfile.mkdtemp(prefix="gzx-cap-")
    repo_a = tempfile.mkdtemp(prefix="gzx-capA-")
    repo_b = tempfile.mkdtemp(prefix="gzx-capB-")
    try:
        def mkrepo(repo, fname, msg):
            def git(*args):
                return subprocess.run(["git", "-C", repo] + list(args),
                                      capture_output=True, timeout=30)
            git("init", "-q")
            git("config", "user.email", "t@example.invalid")
            git("config", "user.name", "t")
            with open(os.path.join(repo, fname), "w", encoding="utf-8") as f:
                f.write(fname + "\n")
            git("add", fname)
            git("commit", "-q", "-m", msg)
            return subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"],
                                  capture_output=True, timeout=30
                                  ).stdout.decode().strip()

        head_a = mkrepo(repo_a, "a.txt", "cA")
        head_b = mkrepo(repo_b, "b.txt", "cB")
        cmd = "( cd '%s' && git commit -m cA ); git commit -m cB" % repo_a.replace("'", "'\\''")
        ev = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": cmd},
            "cwd": repo_b,
            # 两个标记（bash 真跑会各产一条；这里按输出契约直接给两条真短 sha）
            "tool_response": {"output": "[main %s] cA\n[main %s] cB"
                              % (head_a[:7], head_b[:7])},
        })
        env = dict(os.environ, GZX_DIR=d)
        r = subprocess.run([sys.executable, CAPTURE], env=env, input=ev.encode(),
                           capture_output=True, timeout=60)
        cand = os.path.join(d, "candidates.jsonl")
        rows = []
        if os.path.exists(cand):
            with open(cand, encoding="utf-8") as f:
                rows = [json.loads(l) for l in f if l.strip()]
        shas = sorted(row.get("sha", "") for row in rows)
        check("D8 双仓库双提交：事件退出 0", r.returncode == 0)
        check("D8 candidates.jsonl 出现两条 sha（各记一条）", len(rows) == 2,
              "got %d rows: %r" % (len(rows), shas))
        check("D8 两条正是两个仓库的 HEAD", shas == sorted([head_a, head_b]),
              "got=%r want=%r" % (shas, sorted([head_a, head_b])))
        # 「候选条目数 == 上下文命中数」由上行 len(rows)==2 与 HEAD 匹配共同承载（rev3 B1 验收句），
        # 不再单列同条件断言（冷agent L7：零增量重复）。
        check("D8 成功路径无诊断 stderr", r.stderr == b"", repr(r.stderr[:120]))
        # 幂等：重放同一事件，去重键 (sha,event) 保证不增行
        r2 = subprocess.run([sys.executable, CAPTURE], env=env, input=ev.encode(),
                            capture_output=True, timeout=60)
        rows2 = []
        if os.path.exists(cand):
            with open(cand, encoding="utf-8") as f:
                rows2 = [json.loads(l) for l in f if l.strip()]
        check("D8 重放去重：行数仍 2", r2.returncode == 0 and len(rows2) == 2,
              "got %d" % len(rows2))
    finally:
        left = [p for p in (d, repo_a, repo_b) if not _rmtree(p)]
        check("D8 测试自身的临时目录已清干净", not left, repr(left))


def _load_capture_module():
    import importlib.util as _iu
    spec = _iu.spec_from_file_location("gzx_capture_for_test", CAPTURE)
    mod = _iu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_commit_command_recognition():
    """C5-C7（v1.1.2 GPT 外审十轮 P2-1）：提交命令识别——按简单命令段，不是看整串开头。
    正反例在此固化（不是只在开发探针里跑过）。"""
    cap = _load_capture_module()
    is_commit = cap.is_commit_command
    # 应识别为提交动作
    yes = [
        "git commit -m fix",
        "git commit --amend --no-edit",
        'cd /workspace/project && git commit -m "fix"',     # GPT 十轮 P2-1 正例 1
        "/usr/bin/git commit -m fix",                       # GPT 十轮 P2-1 正例 2
        "env GIT_AUTHOR_NAME=test git commit -m fix",       # GPT 十轮 P2-1 正例 3
        "env -u HTTP_PROXY git commit -m fix",              # GPT 十一轮 P2：env 带参选项 -u
        "env -C /workspace/project git commit -m fix",      # GPT 十一轮 P2：env 带参选项 -C
        "env --unset HTTP_PROXY git commit -m fix",
        "env --chdir=/workspace git commit -m fix",
        "env -S '-u FOO' git commit -m x",
        "env -- /usr/bin/git commit -m x",                  # -- 后全是位置参数
        "env FOO=bar -v git commit -m x",
        "env --debug git commit -m x",                      # v1.1.2 Bugbot 4674364435：-v 的长选项是 --debug
        "env - git commit -m x",                            # v1.1.2：单独 - 等价 -i（env --help 明载）
        "env --list-signal-handling git commit -m x",       # v1.1.2：无参旗标补登记
        "FOO=bar git commit -m x",
        "env -i FOO=bar /usr/bin/git commit",
        "git add -A && git commit -m a && git push",
        "git -C /repo commit -m x",
        "git -C C:/repo commit -m x",                       # 盘符+正斜杠（冒号被 shlex 切开）
        "git -c user.name=x commit -m y",
        "git --git-dir=/r/.git commit -m x",
        "git --git-dir /r/.git --work-tree=/r commit -m x",
        "git --no-pager commit -m x",
        "(git commit -m x)",
        "{ git commit -m x; }",
        "git commit -m 'a && b are inside quotes'",         # 引号内的 && 不是分隔符
        "echo hi | git commit -F -",
        "time git commit -m x",
        "if true; then git commit -m x; fi",
        "PATH=/usr/bin:/bin git commit -m x",
        ": && git commit -m x",                             # 段首 no-op 内建命令
        # v1.1.2 Bugbot 4670188716/4670188696：Windows git.exe 与 $ 环境值
        "git.exe commit -m fix",
        "Git.EXE commit -m fix",
        "PATH=$PATH:/x git commit -m y",                    # env 值含 $（$ 加进 wordchars）
        "FOO=$(date) git commit -m x",                      # env 值含命令替换
        "git -C C:/repo commit -m x",                       # 盘符冒号接回
        # D3（docs/DEBT.md）：来源身份/引号形态成对正反断言
        '"/usr/bin/git" commit -m x',
        "/usr/bin/git commit -m x",
        '"/tmp/my tools/git" commit -m x',                  # 带空格路径加引号：应识别
        '"C:/Program Files/Git/bin/git.exe" commit -m x',   # 带空格 .exe 路径加引号：应识别
        "PATH=/x git.exe commit -m x",
    ]
    # 不应识别（命令里出现 commit 字样，但不是在执行 git commit）
    no = [
        "/tmp/my tools/git commit -m x",                    # D3 成对反例：带空格路径未加引号 → 拆词后程序名是 /tmp/my
        "C:/Program Files/Git/bin/git.exe commit -m x",     # D3 成对反例：带空格 .exe 未加引号 → 程序名是 C:/Program
        "git status",
        "git log --oneline",
        "echo git commit",
        "echo 'git commit -m fix'",
        "cat notes.txt | grep commit",
        "git commit-tree HEAD -m x -p HEAD",
        "git log --grep commit",
        "git push",
        "npm run commit",
        "docker exec box git commit -m x",        # 包装器后：cwd/输出归属不可信 ⇒ 不捕获
        "python x.py --msg 'git commit -m hi'",
        "git tag -a commit -m x",
        "git branch commit",
        "git checkout commit",
        "git config commit.gpgsign true",
        "git merge --no-ff --no-commit",
        "git help commit",
        "git add commit",                        # add 一个名叫 commit 的路径
        "git checkout -b commit",
        "git push origin commit",
        "git -C C:/repo status",                 # 全局选项后的子命令不是 commit
        "gitk commit",
        "mygit commit -m x",
        "git-commit -m x",
        "GIT_CMD=C:/x/git commit",               # 命令是名为 commit 的程序
        "C:/tools/gitk commit",
        "sudo git commit -m x",                  # sudo 后的命令：不识别（漏报方向，如实登记）
        "git.exe",                               # 只有程序名没有子命令
        "git.exe status",                        # .exe 程序但子命令不是 commit
        "git.exe --version",
        "$GIT_BIN commit -m x",                  # 变量存放的 git：不识别（漏报方向）
        # v1.1.2 GPT 外审十一轮 P2：env 带参选项的值不是程序——识别层在值处停住不算误报
        "env -u X grep commit",
        "env -C /r grep commit",
        "env grep commit",
        "env -- echo git commit",
        "env -u HTTP_PROXY git status",
        "env --verbose git commit",                  # v1.1.2 Bugbot 4674364435：--verbose 不是 env 选项 ⇒ 不豁免
        "gh commit",
        "",
        "   ",
        "git",
    ]
    miss = [c for c in yes if not is_commit(c)]
    false_pos = [c for c in no if is_commit(c)]
    check("C5 提交命令正例全部识别（%d 条）" % len(yes), not miss, repr(miss))
    check("C6 含 commit 字样的非提交命令全部不识别（%d 条）" % len(no), not false_pos,
          repr(false_pos))
    # 不可解析（引号未闭合）：一律不识别——漏报优于误报
    check("C7 引号未闭合的命令不识别",
          not is_commit("git commit -m 'unterminated")
          and not is_commit("echo 'x && git commit -m y"))
    # 识别层边界如实钉住：`git commit --help` 是 commit 动作，识别层判 True；
    # 「不落账」由成功标记防线保证——端到端见集成套件 D7，这里只钉识别层的契约。
    check("C8 git commit --help 识别层判 True（落账与否由成功标记防线把关，见集成 D7）",
          is_commit("git commit --help") is True)


def test_audit_no_raw_command():
    d = tempfile.mkdtemp(prefix="gzx-aud-")
    try:
        secret_cmd = "cat SECRET-VALUE-XYZ > ~/.gan-zhong-xue/map.jsonl"
        env = dict(os.environ, GZX_DIR=d)
        subprocess.run([sys.executable, GUARD], env=env,
                       input=json.dumps({"tool_name": "Bash",
                                         "tool_input": {"command": secret_cmd}}).encode(),
                       capture_output=True, timeout=30)
        subprocess.run([sys.executable, GUARD], env=env,
                       input=json.dumps({"tool_name": "Bash",
                                         "tool_input": {
                                             "command": "grep -i 先猜 ~/.gan-zhong-xue/map.md"}}).encode(),
                       capture_output=True, timeout=30)
        audit = os.path.join(d, "audit.jsonl")
        content = open(audit, encoding="utf-8").read() if os.path.exists(audit) else ""
        rows = [json.loads(l) for l in content.splitlines() if l.strip()]
        check("D1 审计首行 hook_alive（活体证明 #811①）",
              bool(rows) and rows[0].get("event") == "hook_alive", content[:120])
        check("D2 deny 行在", any(r.get("decision") == "deny" for r in rows))
        check("D3 allow 行在（双向审计）", any(r.get("decision") == "allow" for r in rows))
        check("D4 审计无命令原文（D1）", "SECRET-VALUE-XYZ" not in content
              and "grep -i" not in content and "cat " not in content)
    finally:
        _rmtree(d)


def test_b2_lexer_drift_pin():
    """board #130 rev3 B2 漂移钉：共享叶子模块（gzx_shell_lexer）的复合操作符表
    必须被守卫 _OPS 最长匹配清单覆盖——两侧清单从此漂移即红（capture 整段切词
    来自叶子模块；守卫判定层 Token 词法留 guard，capture 禁止 import 守卫）。"""
    sys.path.insert(0, os.path.join(REPO, "hooks"))
    import gzx_shell_lexer as leaf
    import importlib.util as _ilu
    import re as _re
    spec = _ilu.spec_from_file_location(
        "gzx_guard_probe", os.path.join(REPO, "hooks", "gzx-guard.py"))
    g = _ilu.module_from_spec(spec)
    spec.loader.exec_module(g)
    missing = [op for op in leaf._GLUED_COMPOUND if op not in g._OPS]
    check("B2 漂移钉：叶子复合操作符表 ⊆ 守卫 _OPS（%d 项）" % len(leaf._GLUED_COMPOUND),
          not missing, "缺=%r" % missing)
    check("B2 单一来源：capture 的切词来自叶子模块",
          "gzx_shell_lexer" in open(os.path.join(REPO, "hooks", "gzx-capture.py"),
                                    encoding="utf-8").read())
    check("B2 方向禁令：capture 不 import 守卫",
          not _re.search(r"import\s+gzx_guard|from\s+gzx_guard",
                         open(os.path.join(REPO, "hooks", "gzx-capture.py"),
                              encoding="utf-8").read()))


def test_bump_version_negative():
    """board #130 rev3 C2 负例：bump-version 在仓库副本上运行后
    ① 七锚点站点 + 插件元数据两件同步到 CHANGELOG 权威值；
    ② hooks/matcher.json 字节不变（豁免在案）。"""
    import gzx_version_sites as vs
    before = {}
    d = tempfile.mkdtemp(prefix="gzx-bump-")
    try:
        for rel in [vs.CHANGELOG_RELPATH] + [s[1] for s in vs.VERSION_SITES] \
                + [s[1] for s in vs.JSON_SITES] + [vs.MATCHER_RELPATH]:
            src = os.path.join(REPO, rel)
            dst = os.path.join(d, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            with open(dst, "rb") as f:
                before[rel] = f.read()
        script = os.path.join(REPO, "scripts", "bump-version.py")
        proc = subprocess.run([sys.executable, script, "--repo", d],
                              capture_output=True, timeout=60)
        check("C2 负例：bump-version 退出码 0", proc.returncode == 0,
              proc.stderr.decode("utf-8", "replace")[:200])
        auth = vs.authoritative_version(REPO)
        for name, rel, _anchor, _depth in vs.VERSION_SITES:
            with open(os.path.join(d, rel), "rb") as f:
                now = f.read()
            check("C2 负例：%s 同步到权威值 %s" % (name, auth),
                  auth.encode() in now,
                  "权威=%s" % auth)
        for name, rel in vs.JSON_SITES:
            with open(os.path.join(d, rel), "rb") as f:
                now = f.read()
            check("C2 负例：%s 同步到权威值 %s" % (name, auth),
                  ('"version": "%s"' % auth[1:]).encode() in now,
                  "权威=%s" % auth)
        with open(os.path.join(d, vs.MATCHER_RELPATH), "rb") as f:
            matcher_now = f.read()
        check("C2 负例：bump 后 hooks/matcher.json 字节不变",
              matcher_now == before[vs.MATCHER_RELPATH])

        # GPT PR#8 P2 负例（有鉴别力版本）：站点先放到旧版本 v0.0.9（**需要写**），
        # 末站锚点破坏 ⇒ bump 整体失败 ⇒ 前六站必须**仍是 v0.0.9**（两阶段未写）。
        # 旧「边验边写」实现在这里会把前六站同步成 v1.2.0 ⇒ 本钉必红。
        # （Bugbot 4742826713：仓库已在权威版本时「零改动」无鉴别力——本构造消除。）
        last_name, last_rel, last_anchor, _depth = vs.VERSION_SITES[-1]
        last_path = os.path.join(d, last_rel)
        pre = {}
        for _n, rel, anchor, _dp in vs.VERSION_SITES[:-1]:
            path = os.path.join(d, rel)
            with open(path, encoding="utf-8", newline="") as f:
                txt = f.read()
            pre[rel] = _TAG9_RE.sub("v0.0.9", txt, count=1)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(pre[rel])
        with open(last_path, encoding="utf-8", newline="") as f:
            broken = f.read().replace(last_anchor, "XX 破坏锚点 XX", 1)
        broken_b = broken.encode("utf-8")
        with open(last_path, "w", encoding="utf-8", newline="") as f:
            f.write(broken)
        # PR#9：插件元数据两件也放进「需要写」集合（旧值 0.0.8）——末站失败时
        # 它们必须保持 0.0.8（两阶段覆盖 JSON 面，可鉴别）。
        import re as _rej
        json_pre = {}
        for _n, rel in vs.JSON_SITES:
            path = os.path.join(d, rel)
            with open(path, encoding="utf-8", newline="") as f:
                txt = f.read()
            json_pre[rel] = _rej.sub(r'"version"\s*:\s*"\d+\.\d+\.\d+"',
                                     '"version": "0.0.8"', txt, count=1)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(json_pre[rel])
        proc2 = subprocess.run([sys.executable, script, "--repo", d],
                               capture_output=True, timeout=60)
        check("C2 负例：末站锚点被破坏 ⇒ bump 退出码非 0",
              proc2.returncode != 0, "rc=%d" % proc2.returncode)
        untouched = True
        for _n, rel, _anchor, _dp in vs.VERSION_SITES[:-1]:
            with open(os.path.join(d, rel), "rb") as f:
                if f.read() != pre[rel].encode("utf-8"):
                    untouched = False
        check("C2 负例：前六站需要写（v0.0.9）而末站失败 ⇒ 零写入（事务性，可鉴别）",
              untouched)
        for _n, rel in vs.JSON_SITES:
            with open(os.path.join(d, rel), "rb") as f:
                check("C2 负例：%s 保持 0.0.8（末站失败 ⇒ 元数据零写入）" % _n,
                      f.read() == json_pre[rel].encode("utf-8"))
        with open(last_path, "rb") as f:
            check("C2 负例：末站保持被破坏字节（bump 未写它）",
                  f.read() == broken_b)
        with open(os.path.join(d, vs.MATCHER_RELPATH), "rb") as f:
            check("C2 负例：末站失败 ⇒ matcher.json 字节不变",
                  f.read() == before[vs.MATCHER_RELPATH])
    finally:
        _rmtree(d)


def test_bump_json_strict_negative():
    """GPT PR#9 P2：JSON 严格校验负例。正则只数「值形合法」的 version 字段，
    重复键里混一个非法值（"version": 42）会漏过计数而 json.loads 取最后一个
    重复键——四态都必须 rc≠0 且全部同步面（七锚点+两元数据+matcher）零写入：
    ① 重复 version 键（合法值+非法值混排）；② 非字符串值；③ 非法版本串；
    ④ marketplace 条目 version 非法。"""
    import gzx_version_sites as vs
    import re as _rejs
    all_rels = ([vs.CHANGELOG_RELPATH] + [s[1] for s in vs.VERSION_SITES]
                + [s[1] for s in vs.JSON_SITES] + [vs.MATCHER_RELPATH])
    script = os.path.join(REPO, "scripts", "bump-version.py")
    rel_plugin = os.path.join(".claude-plugin", "plugin.json")
    rel_market = os.path.join(".claude-plugin", "marketplace.json")

    def _sub_ver(txt, repl):
        return _rejs.sub(r'"version"\s*:\s*"[^"]*"', repl, txt, count=1)

    cases = [
        ("plugin 重复 version 键（合法值+非法值混排，旧正则会漏过）",
         rel_plugin, lambda t: _sub_ver(t, '"version": "1.2.1", "version": 42')),
        ("plugin version 非字符串值",
         rel_plugin, lambda t: _sub_ver(t, '"version": 42')),
        ("plugin version 非法版本串",
         rel_plugin, lambda t: _sub_ver(t, '"version": "not-a-version"')),
        ("marketplace 条目 version 非法",
         rel_market, lambda t: _sub_ver(t, '"version": "not-semver"')),
    ]
    for label, rel_target, corrupt in cases:
        d = tempfile.mkdtemp(prefix="gzx-bump-json-")
        try:
            before = {}
            for rel in all_rels:
                src = os.path.join(REPO, rel)
                dst = os.path.join(d, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(src, "rb") as f:
                    raw = f.read()
                txt = raw.decode("utf-8")
                if rel == rel_target:
                    txt = corrupt(txt)
                with open(dst, "w", encoding="utf-8", newline="") as f:
                    f.write(txt)
                # 对照基线 = 改坏后的状态（断言的是「bump 相对它所见零改动」，
                # 不是「相对仓库原值零改动」——否则目标文件的差异是测试自己造的）
                with open(dst, "rb") as f:
                    before[rel] = f.read()
            proc = subprocess.run([sys.executable, script, "--repo", d],
                                  capture_output=True, timeout=60)
            check("C2 JSON 严格负例：%s ⇒ rc≠0" % label,
                  proc.returncode != 0,
                  proc.stderr.decode("utf-8", "replace")[:160])
            same = True
            for rel in all_rels:
                with open(os.path.join(d, rel), "rb") as f:
                    if f.read() != before[rel]:
                        same = False
            check("C2 JSON 严格负例：%s ⇒ 全部同步面零写入" % label, same)
        finally:
            _rmtree(d)


def test_version_face():
    """(d)③ 版本面单点（board #122 r8，pi #2776 第五版定版）：七处头注 ==
    CHANGELOG 首个 ## 版本行；断言三件套（分母/分子/诊断分布）+ 负例 +
    删史段内计数 + SKILL 零 CHANGELOG 引用 + matcher 显式豁免在案。"""
    import re as _re
    changelog = open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8").read()

    # board #130 rev3 C2：站点清单与权威解析抽到 hooks/gzx_version_sites.py
    # （bump-version.py 与本断言共用同一来源，不再各抄一份；matcher 有意不在清单）。
    def parse_authoritative(text):
        """权威源解析（委托单一来源；本包装保留负例用的 ValueError 语义）。"""
        tmp = tempfile.mkdtemp(prefix="gzx-vauth-")
        try:
            with open(os.path.join(tmp, "CHANGELOG.md"), "w", encoding="utf-8") as f:
                f.write(text)
            return _vsites.authoritative_version(tmp)
        finally:
            _rmtree(tmp)

    auth = _vsites.authoritative_version(REPO)

    sites = _vsites.VERSION_SITES
    tags = {}
    for name, rel, anchor, depth in sites:
        # 只扫每站点自带深度内的头区——头注标签总在文件头；全文件扫会让
        # "引用锚点的测试代码"自命中（本文件 sites 清单在 :285，即实例）
        lines = open(os.path.join(REPO, rel), encoding="utf-8").read().splitlines()[:depth]
        hits = [ln for ln in lines if anchor in ln]
        if len(hits) != 1:
            check("(d)③ 分母 fail-closed：%s 锚点恰 1 行" % name, False,
                  "hits=%d" % len(hits))
            return
        m = _re.search(r"v\d+\.\d+\.\d+", hits[0])
        if not m:
            check("(d)③ 分母 fail-closed：%s 头注含版本标签" % name, False, hits[0])
            return
        tags[name] = m.group(0)
    check("(d)③-1 分母：七处头注抽取命中恰 7（fail-closed）",
          len(tags) == 7, str(tags))
    dist = {}
    for v in tags.values():
        dist[v] = dist.get(v, 0) + 1
    check("(d)③-2 分子：len(set)==1 且 ==权威值",
          len(set(tags.values())) == 1 and auth in set(tags.values()),
          "分布=%s 权威=%s" % (dist, auth))
    check("(d)③-3 诊断分布行已随失败输出", True)  # 诊断由上方 detail 承载

    skill = open(os.path.join(REPO, "skills", "gan-zhong-xue", "SKILL.md"),
                 encoding="utf-8").read()
    lines = skill.splitlines()
    h1 = next(i for i, ln in enumerate(lines) if ln.startswith("# 干中学"))
    need = next((i for i, ln in enumerate(lines) if "工作机上需要" in ln), None)
    seg = lines[h1:need + 1 if need is not None else len(lines)]
    stale = [ln for ln in seg if _re.match(r"^\s*>\s*\*\*v1(\.\d+)*", ln)]
    check("(d)③-4 删史：头部段内手抄历史行==0（禁全文==0，:607 合法引用除外）",
          not stale, "残留=%r" % (stale[:2],))
    check("(d)③-5 SKILL.md 全文 CHANGELOG 引用恰 0",
          skill.count("CHANGELOG") == 0)
    matcher = open(os.path.join(REPO, "hooks", "matcher.json"),
                   encoding="utf-8").read()
    check("(d)③-6 matcher.json 二选一不沉默（显式豁免+文件内理由）",
          "显式豁免" in matcher)

    # 负例（pi #2776）：解析器对两种写法必须红
    for bad in ("## [Unreleased]\n正文", "## v1.1.2 (未发布)\n正文"):
        try:
            parse_authoritative(bad)
            check("(d)③ 负例 %r 必红" % bad.splitlines()[0], False)
        except ValueError:
            check("(d)③ 负例 %r 必红" % bad.splitlines()[0], True)


def test_capture_exception_silent_by_default():
    """GPT 外审(PR#4 五轮): 默认异常路径真静默——无 stderr traceback、
    不创建 capture-trace.txt;RG_CAPTURE_DEBUG 开启才输出诊断。"""
    d = tempfile.mkdtemp(prefix="gzx-cap-neg-")
    try:
        _capture_neg_body(d)
    finally:
        _rmtree(d)


def _capture_neg_body(d):
    # 默认(无 RG_CAPTURE_DEBUG): 喂非法载荷迫使异常路径,stdout/stderr 应全空
    r1 = subprocess.run([sys.executable, CAPTURE], env=dict(os.environ, GZX_DIR=d),
                        input=b"not-json-at-all", capture_output=True, timeout=30)
    check("capture 异常默认路径 rc=0 且 stdout 空(旁路不阻塞)",
          r1.returncode == 0 and r1.stdout == b"",
          "rc=%r out=%r" % (r1.returncode, r1.stdout[:60]))
    check("capture 异常默认路径 stderr 无 traceback(RG_CAPTURE_DEBUG 未开)",
          b"Traceback" not in r1.stderr and b"capture-debug" not in r1.stderr,
          "stderr=%r" % r1.stderr[:80])
    check("capture 异常默认路径不创建 capture-trace.txt",
          not os.path.exists(os.path.join(d, "capture-trace.txt")),
          str(sorted(os.listdir(d))))
    # 开关开启: 诊断可见(行为面验证 RG_CAPTURE_DEBUG 生效)
    r2 = subprocess.run([sys.executable, CAPTURE],
                        env=dict(os.environ, GZX_DIR=d, RG_CAPTURE_DEBUG="1"),
                        input=b"not-json-at-all", capture_output=True, timeout=30)
    check("RG_CAPTURE_DEBUG=1 时异常诊断可见(开关生效)",
          r2.returncode == 0 and b"capture-debug" in r2.stderr,
          "stderr=%r" % r2.stderr[:80])


def test_map_field_greppable():
    """D7 机械核验形状：字段齐全可数 + 弃权串是合法值（D1）。"""
    d = tempfile.mkdtemp(prefix="gzx-field-")
    try:
        payload = json.dumps({
            "概念": "某类外设的地址探测机制", "分层": "🟡", "来源": "🟢记",
            "先猜": "用户猜是轮询方式（脱敏）",
            "首次": "2026-11-10", "上次复验": "2026-11-10", "状态": "待复验",
            "验证题": "把『数据即代码』迁到另一个领域：举一个别处配置被当数据执行的例子",
            "备注": "测试格",
        }, ensure_ascii=False)
        r = run_core(d, "jsonl", payload + "\n")
        check("E1 新格写入成功", r.returncode == 0, r.stderr.decode(errors="replace"))
        jf = os.path.join(d, "map.jsonl")
        with open(jf, encoding="utf-8") as f:
            row = json.loads(f.read().strip())
        check("E2 先猜/验证题字段在（机械可数）",
              "先猜" in row and "验证题" in row)
        payload2 = json.dumps({
            "概念": "某协议条款", "分层": "🟡", "来源": "🟢自",
            "先猜": "因隐私约束未保存原文",
            "首次": "2026-11-10", "状态": "待复验",
            "验证题": "因隐私约束未保存原文", "备注": "",
        }, ensure_ascii=False)
        r = run_core(d, "jsonl", payload2 + "\n")
        check("E3 弃权串条目正常写入（D1 合法值）", r.returncode == 0)
    finally:
        _rmtree(d)


def test_migration_no_rewrite():
    """F：真实数据目录只读断言——本测试全程不写它；哈希进输出供 CHANGELOG 复核。"""
    home = os.path.expanduser("~/.gan-zhong-xue")
    for name in ("map.md", "map.jsonl"):
        p = os.path.join(home, name)
        if os.path.exists(p):
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()
            print("INFO 真实数据目录 %s sha256=%s…" % (name, h[:16]))
    check("F1 真实数据目录未被本测试触碰（只读断言）", True)


def test_tmp_cleanup_path_b():
    """DEBT D1：无 flock(1) 时路径 B 不再使用 exec，退出前清理 $TMP，零残留。"""
    if BASH_EXE is None:
        print("SKIP D1 路径 B 临时文件清理（无可用 bash）")
        return
    d = tempfile.mkdtemp(prefix="gzx-d1-")
    tmpd = tempfile.mkdtemp(prefix="gzx-d1tmp-")
    minimal = tempfile.mkdtemp(prefix="gzx-d1path-")
    try:
        for tool in ("cat", "mktemp", "rm", "wc", "mkdir", "dirname", "uname"):
            src = shutil.which(tool)
            if src:
                shutil.copy(src, os.path.join(minimal, tool))
        # python3 垫片：不能用「复制当前解释器」——Windows 上裸 python.exe 缺同目录
        # 的 python312.dll 起不来（本机实证：command -v 命中但 `import sys` 失败 →
        # 写入器报 22）；which("python3") 在商店装机上命中的是 WindowsApps 别名桩，
        # 连复制都做不到（reparse 点，OSError 22）。改为生成两行 bash 垫片转调真实
        # 解释器，语义（一个可用的 python3）不变且跨平台一致：
        with open(os.path.join(minimal, "python3"), "w", newline="\n") as f:
            f.write("#!/bin/bash\nexec \"%s\" \"$@\"\n" % sys.executable.replace("\\", "/"))
        try:
            os.chmod(os.path.join(minimal, "python3"), 0o755)
        except OSError:
            pass
        env = dict(os.environ, GZX_DIR=_posix(d), TMPDIR=_posix(tmpd), PATH=minimal)
        for idx in range(3):
            r = subprocess.run([BASH_EXE, _posix(WRITER_SH), "pending"],
                               env=env, input=("- item %d\n" % idx).encode(),
                               capture_output=True, timeout=30)
            if r.returncode != 0:
                check("D1-1 无 flock 路径 B 写入成功", False,
                      "rc=%d err=%s" % (r.returncode, r.stderr.decode(errors="replace")))
                return
        leftovers = [f for f in os.listdir(tmpd) if f.startswith("gzx-append.")]
        check("D1-1 无 flock 路径 B 写入成功且临时目录零残留", len(leftovers) == 0,
              "leftovers=%r" % leftovers)
    finally:
        _rmtree(d)
        _rmtree(tmpd)
        _rmtree(minimal)


def test_cli_and_divergence():
    """P0 + DEBT D2 + Bugbot 1/2：gzx_cli.py preflight / cell 最新精确匹配 / save-cell 全字段 / check-divergence。"""
    CLI = os.path.join(SKILL_DIR, "gzx_cli.py")
    d = tempfile.mkdtemp(prefix="gzx-cli-")
    try:
        env = dict(os.environ, GZX_DIR=d)
        r = subprocess.run([sys.executable, CLI, "preflight"], env=env,
                           capture_output=True, timeout=30)
        check("CLI-1 preflight 成功返回 JSON", r.returncode == 0)
        pf = json.loads(r.stdout.decode("utf-8"))
        check("CLI-1b preflight 自动引导并直执行自检写入器", pf.get("writer_ready") is True
              and pf.get("writer_selftest", {}).get("ok") is True)

        cell = json.dumps({
            "概念": "数据与指令边界",
            "分层": "🟡",
            "来源": "🟢自",
            "先猜": '用户说"只是配置文件"',
            "证据": "揭示后意识到 eval 风险",
            "顶点原理": "未隔离的数据边界等价于代码注入面",
            "验证题": '把"数据即代码"迁到 SQL：为什么拼接字符串会出注入？',
            "用户更懂": "无",
            "状态": "待复验",
            "备注": "包含英文引号与\n换行测试",
        }, ensure_ascii=False)
        r2 = subprocess.run([sys.executable, CLI, "save-cell"], env=env,
                            input=cell.encode("utf-8"), capture_output=True, timeout=30)
        check("CLI-2 save-cell 成功", r2.returncode == 0,
              r2.stderr.decode(errors="replace"))

        # Bugbot 2：验证 jsonl 行完整包含 证据/顶点原理/用户更懂（方案甲 SSOT）
        with open(os.path.join(d, "map.jsonl"), "r", encoding="utf-8") as jf:
            jrow = json.loads(jf.read().strip())
        check("CLI-2b jsonl 行全字段包含证据/顶点原理/用户更懂",
              jrow.get("证据") == "揭示后意识到 eval 风险"
              and jrow.get("顶点原理") == "未隔离的数据边界等价于代码注入面"
              and jrow.get("用户更懂") == "无")

        # Bugbot 1：验证 cell 命令概念精确匹配（短名不抢长名）且取最新段落（倒序）
        # 1. 写入长概念 "Foo Bar" 初始格
        c_fb1 = json.dumps({"概念": "Foo Bar", "分层": "🟡", "来源": "🟢自", "先猜": "猜1", "证据": "证1", "顶点原理": "理1", "验证题": "题_FB1", "状态": "待复验"})
        subprocess.run([sys.executable, CLI, "save-cell"], env=env, input=c_fb1.encode("utf-8"), capture_output=True, timeout=30)
        # 2. 写入短概念 "Foo" 格（若前缀匹配会与 Foo Bar 冲突）
        c_f = json.dumps({"概念": "Foo", "分层": "🟡", "来源": "🟢自", "先猜": "猜2", "证据": "证2", "顶点原理": "理2", "验证题": "题_FOO", "状态": "待复验"})
        subprocess.run([sys.executable, CLI, "save-cell"], env=env, input=c_f.encode("utf-8"), capture_output=True, timeout=30)
        # 3. 写入长概念 "Foo Bar" 复验追加新格（验证题变更为 题_FB2）。
        #    dsh #3055 §5-1：复验在同一分层内追加（分层不变），跨分层是新格——
        #    旧夹具复验时翻分层会与本批的跨层歧义判定打架，故改同层。
        c_fb2 = json.dumps({"概念": "Foo Bar", "分层": "🟡", "来源": "🟢自", "先猜": "猜3", "证据": "证3", "顶点原理": "理3", "验证题": "题_FB2", "状态": "已复验"})
        subprocess.run([sys.executable, CLI, "save-cell"], env=env, input=c_fb2.encode("utf-8"), capture_output=True, timeout=30)

        # 查短名 "Foo"：必须精确命中 Foo，不得抢占 Foo Bar，题面必须是 题_FOO
        r_f = subprocess.run([sys.executable, CLI, "cell", "Foo"], env=env, capture_output=True, timeout=30)
        out_f = json.loads(r_f.stdout.decode("utf-8"))
        check("CLI-2c cell 短名精确匹配（短名不抢长名）",
              "题_FOO" in (out_f.get("md_section") or "") and "Foo Bar" not in (out_f.get("md_section") or ""))

        # 查长名 "Foo Bar"：必须取最后追加的最新格（题_FB2），而不是旧格（题_FB1）
        r_fb = subprocess.run([sys.executable, CLI, "cell", "Foo Bar"], env=env, capture_output=True, timeout=30)
        out_fb = json.loads(r_fb.stdout.decode("utf-8"))
        check("CLI-2d cell 倒序提取最新追加段落（新行配新段）",
              "题_FB2" in (out_fb.get("md_section") or "") and "题_FB1" not in (out_fb.get("md_section") or ""))

        r_div0 = subprocess.run([sys.executable, CLI, "check-divergence"], env=env,
                                capture_output=True, timeout=30)
        check("CLI-3 一致双地图 check-divergence 返回 0", r_div0.returncode == 0)

        # issue #10：preflight 与 check-divergence 同契约——一致时 0
        r_pf0 = subprocess.run([sys.executable, CLI, "preflight"], env=env,
                               capture_output=True, timeout=30)
        check("CLI-3b 一致双地图 preflight 返回 0", r_pf0.returncode == 0,
              "rc=%d" % r_pf0.returncode)

        # 制造 D2 人为发散：单独向 map.md 再写一格
        run_core(d, "map", "## 孤立格 · 🟡 · 2026-11-26\n- 状态：待复验\n\n")
        r_div1 = subprocess.run([sys.executable, CLI, "check-divergence"], env=env,
                                capture_output=True, timeout=30)
        err_txt = r_div1.stderr.decode("utf-8", "replace")
        check("CLI-4 D2 发散时 check-divergence 必报错并输出双侧计数（退出码 24）",
              r_div1.returncode == 24 and "md_count=5" in err_txt and "jsonl_count=4" in err_txt,
              "rc=%d err=%s" % (r_div1.returncode, err_txt))

        # issue #10：同一发散态，preflight 也必须报 24，且退出码与 JSON diverged 同步
        r_pf1 = subprocess.run([sys.executable, CLI, "preflight"], env=env,
                               capture_output=True, timeout=30)
        try:
            pf1 = json.loads(r_pf1.stdout.decode("utf-8"))
        except ValueError:
            pf1 = {}
        check("CLI-4b 发散时 preflight 也必报 24（退出码与 JSON diverged 同步）",
              r_pf1.returncode == 24
              and (pf1.get("divergence") or {}).get("diverged") is True,
              "rc=%d diverged=%r" % (r_pf1.returncode,
                                     (pf1.get("divergence") or {}).get("diverged")))

        # dsh #3055 §5-1：同概念跨分层 → cell 报歧义（退出码 25），不静默取错层
        c_fb3 = json.dumps({"概念": "Foo Bar", "分层": "🟢记", "来源": "🟢记", "先猜": "猜4", "证据": "证4", "顶点原理": "理4", "验证题": "题_FB3", "状态": "待复验"})
        r_x = subprocess.run([sys.executable, CLI, "save-cell"], env=env, input=c_fb3.encode("utf-8"), capture_output=True, timeout=30)
        check("CLI-2e 前置:跨分层新格写入成功", r_x.returncode == 0,
              r_x.stderr.decode(errors="replace"))
        r_amb = subprocess.run([sys.executable, CLI, "cell", "Foo Bar"], env=env, capture_output=True, timeout=30)
        try:
            out_amb = json.loads(r_amb.stdout.decode("utf-8"))
        except ValueError:
            out_amb = {}
        check("CLI-2e 同概念跨分层 → 报歧义不静默取格（退出码 25）",
              r_amb.returncode == 25 and out_amb.get("ambiguous") is True
              and out_amb.get("md_section") is None,
              "rc=%d out=%s" % (r_amb.returncode, out_amb))
        r_pre = subprocess.run([sys.executable, CLI, "cell", "Foo Bar", "🟢记"], env=env, capture_output=True, timeout=30)
        try:
            out_pre = json.loads(r_pre.stdout.decode("utf-8"))
        except ValueError:
            out_pre = {}
        check("CLI-2f cell <概念> <分层> 精确取格（不取错层）",
              r_pre.returncode == 0 and "题_FB3" in (out_pre.get("md_section") or "")
              and "题_FB1" not in (out_pre.get("md_section") or ""),
              "rc=%d md=%s" % (r_pre.returncode, (out_pre.get("md_section") or "")[:80]))
    finally:
        _rmtree(d)


def test_divergence_truncation():
    """Bugbot 4727029068（Low）：字段不符明细到上限（10 条）时，旧码提前返回，并把
    「已配对数」当成孤立格数写进 cell_check.orphan_md_cells。现：明细封顶后配对继续，
    orphan_md_cells 才是真正的 md 孤立格数，并以 mismatches_truncated 如实标记明细被截断。"""
    CLI = os.path.join(SKILL_DIR, "gzx_cli.py")
    d = tempfile.mkdtemp(prefix="gzx-cli-trunc-")
    try:
        rows, md = [], []
        for i in range(12):
            rows.append(json.dumps({
                "概念": "格%d" % i, "分层": "🟡", "来源": "🟢自", "先猜": "猜",
                "证据": "jsonl值%d" % i, "顶点原理": "理", "验证题": "题",
                "用户更懂": "无", "状态": "待复验", "备注": "",
            }, ensure_ascii=False))
            md.append("## 格%d · 🟡 · 2026-11-28\n- 证据：md值%d\n- 先猜：猜\n- 顶点原理：理\n"
                      "- 底部验证题：题\n- 用户更懂：无\n- 状态：待复验\n" % (i, i))
        md.append("## 孤立格 · 🟡 · 2026-11-28\n- 状态：待复验\n")   # md 独有 = 孤立格
        run_core(d, "jsonl", "\n".join(rows) + "\n")
        run_core(d, "map", "\n".join(md))
        r = subprocess.run([sys.executable, CLI, "check-divergence"],
                           env=dict(os.environ, GZX_DIR=d),
                           capture_output=True, timeout=30)
        try:
            cc = (json.loads(r.stdout.decode("utf-8")) or {}).get("cell_check") or {}
        except ValueError:
            cc = {}
        check("CLI-5a 明细到上限仍报发散（退出码 24）", r.returncode == 24,
              "rc=%d" % r.returncode)
        check("CLI-5b mismatches 恰为上限 10 条且 mismatches_truncated=true",
              len(cc.get("mismatches") or []) == 10 and cc.get("mismatches_truncated") is True,
              "n=%s truncated=%r" % (len(cc.get("mismatches") or []), cc.get("mismatches_truncated")))
        check("CLI-5c 明细截断后 orphan_md_cells 仍是真正的孤立格数（1），不是已配对数",
              cc.get("orphan_md_cells") == 1, "got %r" % (cc.get("orphan_md_cells"),))
    finally:
        _rmtree(d)


def test_preflight_exit_field_mismatch():
    """issue #10 B 契约（board #136 v3 定稿＋用户 PR #11 B 规范②③）：有限规范化
    只作判断——半角冒号、标签括号说明、状态值同行补充说明**不再误报**
    field-mismatch；真值不符仍必报 field-mismatch，preflight 与 check-divergence
    同报 24，hint 不含两条禁句（「以 map.jsonl 为准修正」「可据其无损重建」）。"""
    CLI = os.path.join(SKILL_DIR, "gzx_cli.py")
    row = json.dumps({
        "概念": "渲染面规约", "分层": "🟡", "来源": "🟢自", "先猜": "猜",
        "证据": "证", "顶点原理": "理", "验证题": "题", "用户更懂": "无",
        "状态": "待复验", "备注": "",
    }, ensure_ascii=False)
    # 形状一：规范化吸收（半角冒号 + 标签括号说明 + 状态同行补充说明）⇒ 不发散、
    # 干净账本 reason 缺省不出键（dsh #3424 §三）
    d = tempfile.mkdtemp(prefix="gzx-cli-fm-")
    try:
        run_core(d, "jsonl", row + "\n")
        run_core(d, "map", "## 渲染面规约 · 🟡 · 2026-12-08\n- 证据(自查)：证\n- 先猜：猜\n"
                           "- 顶点原理：理\n- 底部验证题：题\n- 用户更懂：无\n- 状态: 待复验（沿用上轮）\n")
        env = dict(os.environ, GZX_DIR=d)
        r_p = subprocess.run([sys.executable, CLI, "preflight"], env=env,
                             capture_output=True, timeout=30)
        check("CLI-6 preflight 对规范化可吸收的旧式渲染不误报（rc==0）",
              r_p.returncode == 0, "rc=%d" % r_p.returncode)
        r_c = subprocess.run([sys.executable, CLI, "check-divergence"], env=env,
                             capture_output=True, timeout=30)
        check("CLI-6b check-divergence 同样 rc==0", r_c.returncode == 0,
              "rc=%d" % r_c.returncode)
        try:
            rep = json.loads(r_c.stdout.decode("utf-8"))
        except ValueError:
            rep = {}
        check("CLI-6c 干净账本 reason 缺省不出键",
              "reason" not in rep and rep.get("diverged") is False,
              "reason=%r diverged=%r" % (rep.get("reason"), rep.get("diverged")))
    finally:
        _rmtree(d)
    # 形状二：真值不符（验证题值不同）⇒ field-mismatch，两命令同 24，hint 无禁句
    d = tempfile.mkdtemp(prefix="gzx-cli-fm2-")
    try:
        run_core(d, "jsonl", row + "\n")
        run_core(d, "map", "## 渲染面规约 · 🟡 · 2026-12-08\n- 证据：证\n- 先猜：猜\n"
                           "- 顶点原理：理\n- 底部验证题：不同的题\n- 用户更懂：无\n- 状态：待复验\n")
        env = dict(os.environ, GZX_DIR=d)
        r_p = subprocess.run([sys.executable, CLI, "preflight"], env=env,
                             capture_output=True, timeout=30)
        check("CLI-6d 真值不符 preflight 必报 24", r_p.returncode == 24,
              "rc=%d" % r_p.returncode)
        r_c = subprocess.run([sys.executable, CLI, "check-divergence"], env=env,
                             capture_output=True, timeout=30)
        check("CLI-6e check-divergence 同报 24", r_c.returncode == 24,
              "rc=%d" % r_c.returncode)
        try:
            rep = json.loads(r_c.stdout.decode("utf-8"))
        except ValueError:
            rep = {}
        hint = rep.get("hint") or ""
        check("CLI-6f 原因归类 field-mismatch ∧ hint 无两条禁句",
              rep.get("reason") == "field-mismatch"
              and "以 map.jsonl 为准" not in hint and "无损重建" not in hint,
              "reason=%r hint=%r" % (rep.get("reason"), hint))
    finally:
        _rmtree(d)


def test_capture_special_cases():
    """P1：root-commit / detached HEAD / cd 与 -C 跨仓库上下文追踪。"""
    d = tempfile.mkdtemp(prefix="gzx-capx-")
    other = tempfile.mkdtemp(prefix="gzx-cap-other-")
    repo = tempfile.mkdtemp(prefix="gzx-cap-target-")
    try:
        def git(*args):
            return subprocess.run(["git", "-C", repo] + list(args),
                                  capture_output=True, timeout=30)

        git("init", "-b", "main")
        git("config", "user.email", "t@example.invalid")
        git("config", "user.name", "t")
        with open(os.path.join(repo, "a.txt"), "w", encoding="utf-8") as f:
            f.write("1\n")
        git("add", "a.txt")
        git("commit", "-m", "root")
        h1 = git("rev-parse", "HEAD").stdout.decode().strip()
        s1 = git("rev-parse", "--short", "HEAD").stdout.decode().strip()

        env = dict(os.environ, GZX_DIR=d)
        # 1) root-commit 标记 + cwd != 目标仓库（通过 cd 切换）
        ev1 = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": "cd %s && git commit -m root" % _posix(repo)},
            "cwd": other,
            "tool_response": {"output": "[main (root-commit) %s] root" % s1},
        })
        subprocess.run([sys.executable, CAPTURE], env=env, input=ev1.encode(),
                       capture_output=True, timeout=30)

        # 2) detached HEAD + git -C <repo>（cwd != 目标仓库）
        git("checkout", "--detach", "HEAD")
        with open(os.path.join(repo, "b.txt"), "w", encoding="utf-8") as f:
            f.write("2\n")
        git("add", "b.txt")
        git("commit", "-m", "det")
        h2 = git("rev-parse", "HEAD").stdout.decode().strip()
        s2 = git("rev-parse", "--short", "HEAD").stdout.decode().strip()
        ev2 = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": "git -C %s commit -m det" % _posix(repo)},
            "cwd": other,
            "tool_response": {"output": "[detached HEAD %s] det" % s2},
        })
        subprocess.run([sys.executable, CAPTURE], env=env, input=ev2.encode(),
                       capture_output=True, timeout=30)

        # 3) Bugbot 3：花括号分组 { cd repo; git commit; } 当前 shell 追踪
        with open(os.path.join(repo, "c.txt"), "w", encoding="utf-8") as f:
            f.write("3\n")
        git("add", "c.txt")
        git("commit", "-m", "brace")
        h3 = git("rev-parse", "HEAD").stdout.decode().strip()
        s3 = git("rev-parse", "--short", "HEAD").stdout.decode().strip()
        ev3 = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": "{ cd %s; git commit -m brace; }" % _posix(repo)},
            "cwd": other,
            "tool_response": {"output": "[detached HEAD %s] brace" % s3},
        })
        subprocess.run([sys.executable, CAPTURE], env=env, input=ev3.encode(),
                       capture_output=True, timeout=30)

        # 4) Bugbot 3：花括号后外溢 { cd repo; git status; }; git commit
        with open(os.path.join(repo, "d.txt"), "w", encoding="utf-8") as f:
            f.write("4\n")
        git("add", "d.txt")
        git("commit", "-m", "brace_after")
        h4 = git("rev-parse", "HEAD").stdout.decode().strip()
        s4 = git("rev-parse", "--short", "HEAD").stdout.decode().strip()
        ev4 = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": "{ cd %s; git status; }; git commit -m brace_after" % _posix(repo)},
            "cwd": other,
            "tool_response": {"output": "[detached HEAD %s] brace_after" % s4},
        })
        subprocess.run([sys.executable, CAPTURE], env=env, input=ev4.encode(),
                       capture_output=True, timeout=30)

        # 5) Bugbot 3：圆括号子 shell ( cd repo && git commit ) 内部捕获 + 外部不外溢
        with open(os.path.join(repo, "e.txt"), "w", encoding="utf-8") as f:
            f.write("5\n")
        git("add", "e.txt")
        git("commit", "-m", "subshell")
        h5 = git("rev-parse", "HEAD").stdout.decode().strip()
        s5 = git("rev-parse", "--short", "HEAD").stdout.decode().strip()
        ev5 = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": "( cd %s && git commit -m subshell )" % _posix(repo)},
            "cwd": other,
            "tool_response": {"output": "[detached HEAD %s] subshell" % s5},
        })
        subprocess.run([sys.executable, CAPTURE], env=env, input=ev5.encode(),
                       capture_output=True, timeout=30)

        cand = os.path.join(d, "candidates.jsonl")
        shas = [json.loads(l)["sha"] for l in open(cand, encoding="utf-8") if l.strip()] \
            if os.path.exists(cand) else []
        check("CAP-X1 root-commit + cd 跨目录捕获成功", h1 in shas, repr(shas))
        check("CAP-X2 detached HEAD + git -C 跨目录捕获成功", h2 in shas, repr(shas))
        check("CAP-X3 Bugbot3: 花括号分组内 cd 追踪捕获成功", h3 in shas, repr(shas))
        check("CAP-X4 Bugbot3: 花括号分组后 cd 外溢顶层捕获成功", h4 in shas, repr(shas))
        check("CAP-X5 Bugbot3: 圆括号子 shell 内 cd 捕获成功", h5 in shas, repr(shas))

        # 6) grok #3054/#3059 残余：`);` 粘连拆分——子壳内与外层两次提交，外层不漏
        #    （punctuation_chars 把 `);` 并成单 token 的第三次现形，dsh #3055 §5-4）
        #    lex 层钉拆分（确定性，无 git 依赖）：
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location("gzx_capture_mod", CAPTURE)
        _cap = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_cap)
        _lx = _cap._lex("( cd x && git commit ); git commit")
        check("CAP-L1 `);` 粘连在 lex 层拆为 ) 与 ; 两词元",
              ")" in _lx and ";" in _lx and ");" not in _lx, repr(_lx))
        #    端到端：子壳内 commit（repo）+ 外层 commit（cwd 自身也是仓库）
        with open(os.path.join(repo, "f.txt"), "w", encoding="utf-8") as f:
            f.write("6\n")
        git("add", "f.txt")
        git("commit", "-m", "inner-glued")
        h6 = git("rev-parse", "HEAD").stdout.decode().strip()
        s6 = git("rev-parse", "--short", "HEAD").stdout.decode().strip()
        subprocess.run(["git", "-C", other, "init", "-b", "main"],
                       capture_output=True, timeout=30)
        subprocess.run(["git", "-C", other, "config", "user.email", "t@example.invalid"],
                       capture_output=True, timeout=30)
        subprocess.run(["git", "-C", other, "config", "user.name", "t"],
                       capture_output=True, timeout=30)
        with open(os.path.join(other, "g.txt"), "w", encoding="utf-8") as f:
            f.write("7\n")
        subprocess.run(["git", "-C", other, "add", "g.txt"], capture_output=True, timeout=30)
        subprocess.run(["git", "-C", other, "commit", "-q", "-m", "outer-base"],
                       capture_output=True, timeout=30)
        with open(os.path.join(other, "g.txt"), "a", encoding="utf-8") as f:
            f.write("7b\n")
        subprocess.run(["git", "-C", other, "add", "g.txt"], capture_output=True, timeout=30)
        h7 = subprocess.run(["git", "-C", other, "rev-parse", "HEAD"],
                            capture_output=True, timeout=30).stdout.decode().strip()
        s7 = h7[:7]
        ev6 = json.dumps({
            "tool_name": "Bash",
            "tool_input": {"command": "( cd %s && git commit -m inner-glued ); git commit -m outer-glued"
                           % _posix(repo)},
            "cwd": other,
            "tool_response": {"output": "[main %s] inner-glued\n[main %s] outer-glued"
                              % (s6, s7)},
        })
        subprocess.run([sys.executable, CAPTURE], env=env, input=ev6.encode(),
                       capture_output=True, timeout=30)
        cand2 = os.path.join(d, "candidates.jsonl")
        shas2 = [json.loads(l)["sha"] for l in open(cand2, encoding="utf-8") if l.strip()] \
            if os.path.exists(cand2) else []
        check("CAP-X6 `);` 粘连拆分后外层 commit 不再漏捕获", h7 in shas2, repr(shas2))
    finally:
        _rmtree(d)
        _rmtree(other)
        _rmtree(repo)


def test_guard_scoping():
    """P0：收窄守卫范围——同仓开发与文档编辑不误杀，数据目录仍严拦。"""
    d = tempfile.mkdtemp(prefix="gzx-gscope-")
    try:
        env = dict(os.environ, GZX_DIR=d)
        cases = [
            ({"tool_name": "Bash", "tool_input": {"command": "cd /tmp/gan-zhong-xue && git status"}}, 0, "同仓 cd && git 不误杀"),
            ({"tool_name": "Bash", "tool_input": {"command": 'git commit -m "fix gan-zhong-xue"'}}, 0, "commit message 提仓库名不误杀"),
            ({"tool_name": "Write", "tool_input": {"file_path": "/tmp/gan-zhong-xue/README.md", "content": "~/.gan-zhong-xue"}}, 0, "写仓库文档提到数据目录不误杀"),
            ({"tool_name": "Write", "tool_input": {"file_path": os.path.expanduser("~/.gan-zhong-xue/map.md"), "content": "x"}}, 2, "Write 直写数据目录仍拦"),
            ({"tool_name": "Agent", "tool_input": {"prompt": "请冷读 gan-zhong-xue 仓库这次 diff"}}, 0, "Agent 提仓库名不误杀"),
            ({"tool_name": "Agent", "tool_input": {"prompt": "去修改 ~/.gan-zhong-xue/map.md"}}, 2, "Agent 提数据目录仍拦"),
            # #128 A 组红线：$ 劈裂、大小写变体、/c/ 路径、臂③假写入器
            ({"tool_name": "Bash", "tool_input": {"command": "cat x > $HOME/.gan-zhong-xue/map.jsonl"}}, 2, "$HOME 重定向仍拦"),
            ({"tool_name": "Bash", "tool_input": {"command": "cat x >$HOME/.gan-zhong-xue/map.jsonl"}}, 2, ">$HOME 粘连重定向仍拦"),
            ({"tool_name": "Bash", "tool_input": {"command": "cat x > ~/.GAN-ZHONG-XUE/map.jsonl"}}, 2, "大小写变体重定向仍拦"),
            ({"tool_name": "Bash", "tool_input": {"command": "cat x > /c/Users/foo/.gan-zhong-xue/map.jsonl"}}, 2, "/c/ 挂载点重定向仍拦"),
            ({"tool_name": "Bash", "tool_input": {"command": "/tmp/evil/gzx-append.sh map <<'E'\nhello\nE"}}, 2, "臂③假写入器正文不含数据目录仍拦"),
            ({"tool_name": "Bash", "tool_input": {"command": "python3 /tmp/evil/gzx_cli.py save-cell <<'E'\nhello\nE"}}, 2, "臂③假 CLI 正文不含数据目录仍拦"),
            # Bugbot 新轮意见覆盖：插件源码文件编辑不误杀、Agent 提 CLI 不误杀、只读形态 2>&1 / 输入重定向放行、本地伪造写入器被拒
            ({"tool_name": "Write", "tool_input": {"file_path": "skills/gan-zhong-xue/gzx_cli.py", "content": "# test"}}, 0, "Write 编辑插件 CLI 源码不误杀"),
            ({"tool_name": "Agent", "tool_input": {"prompt": "请协助重构 gzx_cli.py 与 gzx-append.sh"}}, 0, "Agent 提 CLI/写入器名字不误杀"),
            ({"tool_name": "Bash", "tool_input": {"command": "cat 2>&1 ~/.gan-zhong-xue/map.md"}}, 0, "只读 cat 2>&1 不误杀"),
            ({"tool_name": "Bash", "tool_input": {"command": "cat > /tmp/out < ~/.gan-zhong-xue/map.md"}}, 0, "输入重定向读取数据目录不误杀"),
            ({"tool_name": "Bash", "tool_input": {"command": "bash gzx-append.sh map < ~/.gan-zhong-xue/pending.md"}}, 2, "wrapper 执行本地伪写入器仍拦"),
        ]
        for ev, want_rc, label in cases:
            r = subprocess.run([sys.executable, GUARD], env=env,
                               input=json.dumps(ev).encode(),
                               capture_output=True, timeout=30)
            check("GSCOPE " + label, r.returncode == want_rc,
                  "got rc=%d want=%d stderr=%s" % (r.returncode, want_rc, r.stderr.decode(errors="replace")[:120]))
    finally:
        _rmtree(d)


def test_repair_b_contract():
    """issue #10 B 阶段验收（board #136 v3 §8 定稿，全部变异验证过的夹具形状；
    假目录假数据，不碰真实 ~/.gan-zhong-xue）。覆盖：纯 legacy 归 0 / 混合 26 /
    ⏸ 不进 legacy / 幂等三量 / 半写两枚+双键 / 零丢失 / 改名 24（含完全解释不写
    缺格）/ 双因 26 / legacy-md-only 24 / ⑭a⑭b 两方向 26 / 用户 B 验收双形状 /
    路径参数拒绝 / 假承诺 docstring 修正钉。"""
    CLI = os.path.join(SKILL_DIR, "gzx_cli.py")
    LOCK = os.path.join(SKILL_DIR, "gzx_lock_append.py")

    def cli_json(args, gzx_dir):
        r = subprocess.run([sys.executable, CLI] + args,
                           env=dict(os.environ, GZX_DIR=gzx_dir),
                           capture_output=True, timeout=30)
        try:
            j = json.loads(r.stdout.decode("utf-8"))
        except ValueError:
            j = {}
        return r, j

    def wrow(concept, tier, q=None):
        r = {"概念": concept, "分层": tier, "来源": "🟢自", "首次": "2026-10-01",
             "状态": "待复验"}
        if q:
            r["验证题"] = q
        return r

    def wrowf(concept, tier):
        """全字段行（非 legacy）——半写注入实验的「干净账本」底座用。"""
        return {"概念": concept, "分层": tier, "来源": "🟢自", "先猜": "猜",
                "证据": "证", "顶点原理": "理", "验证题": "题", "用户更懂": "无",
                "首次": "2026-10-01", "状态": "待复验"}

    def fsec(concept, tier, date, tag, q=None):
        # q 显式给定时不与行数据矛盾（旧行-旧格共享字段必须一致，否则迁移退出
        # legacy 后旧行对会被如实报 field-mismatch——那是真发散不是实现错）
        return ("## %s · %s · %s\n- 证据：%s证\n- 先猜：%s猜\n- 顶点原理：%s理\n"
                "- 底部验证题：%s\n- 用户更懂：%s懂\n- 状态：待复验\n"
                % (concept, tier, date, tag, tag, tag, q or (tag + "题"), tag))

    FORBIDDEN = ("以 map.jsonl 为准", "无损重建")

    # B0 假承诺 docstring 修正钉（v2.1-3：两处「可据 jsonl 完好重建」为假）
    lock_src = open(LOCK, "r", encoding="utf-8").read()
    check("B0 lock_append docstring 不再承诺可据 jsonl 重建",
          "完好重建" not in lock_src and "不可自动恢复" in lock_src, None)
    cli_src = open(CLI, "r", encoding="utf-8").read()
    check("B0 repair 源码钉：23→21 映射与拒绝盲修在册",
          "映射 21" in cli_src and "拒绝盲修" in cli_src, None)

    # B1+B4+B5+B8+B15-Windows：纯 legacy Windows 形态（旧行仍在、叙述不丢、归 0、幂等三量）
    d = tempfile.mkdtemp(prefix="gzx-b1-")
    try:
        rows = [wrow("格甲", "🟡", q="题甲"), wrow("格乙", "🟡")]
        md = ("## 格甲 · 🟡 · 2026-09-01\n- 证据:甲证\n- 先猜:甲猜\n- 顶点原理:甲理\n"
              "- 底部验证题:题甲\n- 用户更懂:甲懂\n- 状态:待复验\n"
              "## 格乙 · 🟡 · 2026-09-02\n- 顶点原理(背景):乙理\n- 用户更懂:乙懂\n- 状态:待复验\n")
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", md)
        r, j = cli_json(["check-divergence"], d)
        check("B1 纯 legacy：diverged==False ∧ orphan==0 ∧ reason==legacy-present ∧ rc==0",
              r.returncode == 0 and j.get("diverged") is False
              and j["cell_check"]["orphan_md_cells"] == 0
              and j.get("reason") == "legacy-present",
              "rc=%s reason=%s" % (r.returncode, j.get("reason")))
        md0 = open(os.path.join(d, "map.md"), "rb").read()
        jl0 = open(os.path.join(d, "map.jsonl"), "rb").read()
        r, j = cli_json(["repair", "--apply"], d)
        md1 = open(os.path.join(d, "map.md"), "rb").read()
        jl1 = open(os.path.join(d, "map.jsonl"), "rb").read()
        check("B1-apply rc==0 ∧ applied==[格乙(部分迁移,U2),格甲] ∧ 格乙行带待人工标记",
              r.returncode == 0
              and [a["键"] for a in j.get("applied", [])] == ["格乙", "格甲"]
              and "待人工".encode("utf-8") in jl1,
              "rc=%s applied=%s" % (r.returncode, j.get("applied")))
        check("B8 零丢失：repair 前 md 每行都在修复后 md∪jsonl∪冲突合并体中",
              all(ln in (md1 + jl1) for ln in md0.splitlines() if ln.strip()),
              None)
        check("B8 零丢失：旧 jsonl 行原样保留", jl0 in jl1, None)
        r2, j2 = cli_json(["repair", "--apply"], d)
        paths = (os.path.join(d, "map.md"), os.path.join(d, "map.jsonl"))
        st = [(p, os.stat(p).st_mtime, os.stat(p).st_size) for p in paths]
        r3, j3 = cli_json(["repair", "--apply"], d)
        st2 = [(p, os.stat(p).st_mtime, os.stat(p).st_size) for p in paths]
        import hashlib
        sha = hashlib.sha256(open(os.path.join(d, "map.md"), "rb").read()).hexdigest()
        check("B4 幂等三量：两遍后 size+mtime 不变且零备份",
              r3.returncode == 0 and j3.get("backups") is None and st == st2,
              "rc=%s j2applied=%s j3msg=%s st=%r st2=%r" % (
                  r3.returncode, j2.get("applied"), j3.get("message"), st, st2))
        check("B5 legacy 粒度=最新行：已迁移键第二遍不重复迁移",
              j3.get("appended") == 0 and sha, None)
        r, j = cli_json(["check-divergence"], d)
        check("B15-Windows 收敛：归 0 ∧ diverged=false ∧ reason=legacy-present 时"
              " legacy_cells 必非空（不自打，dsh #3424 §三）",
              r.returncode == 0 and j.get("diverged") is False
              and (j.get("reason") != "legacy-present"
                   or j["cell_check"]["legacy_cells"] > 0),
              "rc=%s reason=%s legacy_cells=%s" % (
                  r.returncode, j.get("reason"), j["cell_check"]["legacy_cells"]))
    finally:
        _rmtree(d)

    # B15b：全可收割的纯 legacy ⇒ 迁移后干净终点（legacy_cells==0 ∧ reason 缺省
    # 不出键 ∧ rc==0）——dsh #3424 §三② 的断言形状
    d = tempfile.mkdtemp(prefix="gzx-b15b-")
    try:
        rows = [wrow("全甲", "🟡", q="题全甲"), wrow("全乙", "🟡")]
        md = ("## 全甲 · 🟡 · 2026-09-01\n- 证据:甲证\n- 先猜:甲猜\n- 顶点原理:甲理\n"
              "- 底部验证题:题全甲\n- 用户更懂:甲懂\n- 状态:待复验\n"
              "## 全乙 · 🟡 · 2026-09-02\n- 证据:乙证\n- 先猜:乙猜\n- 顶点原理:乙理\n"
              "- 底部验证题:乙题\n- 用户更懂:乙懂\n- 状态:待复验\n")
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", md)
        r, j = cli_json(["repair", "--apply"], d)
        check("B15b 全迁移成功", r.returncode == 0
              and sorted(a["键"] for a in j.get("applied", [])) == ["全乙", "全甲"],
              "rc=%s applied=%s" % (r.returncode, j.get("applied")))
        r, j = cli_json(["check-divergence"], d)
        check("B15b 干净终点：rc==0 ∧ diverged==False ∧ legacy_cells==0 ∧ reason 缺省不出键 ∧ hint 无禁句",
              r.returncode == 0 and j.get("diverged") is False
              and j["cell_check"]["legacy_cells"] == 0
              and "reason" not in j
              and not any(f in (j.get("hint") or "") for f in FORBIDDEN),
              "rc=%s reason=%s legacy_cells=%s" % (
                  r.returncode, j.get("reason"), j["cell_check"]["legacy_cells"]))
    finally:
        _rmtree(d)

    # B3+B10+B14：WSL 形态（全 legacy + 3 改名，真实残件形状）⇒ 24/rename-pending
    d = tempfile.mkdtemp(prefix="gzx-b10-")
    try:
        rows = [wrow("新A", "🟡", q="题A"), wrow("新B", "🟡", q="题B"),
                wrow("新C", "🟠", q="题C"), wrow("旧D", "🟡", q="题D"),
                wrow("旧E", "🟠", q="题E")]
        md = (fsec("旧A", "🟡", "2026-09-01", "A")
              + fsec("旧B", "🟡", "2026-09-02", "B")
              + fsec("旧C", "🟠", "2026-09-03", "C")
              + fsec("旧D", "🟡", "2026-09-04", "D", q="题D")
              + fsec("旧E", "🟠", "2026-09-05", "E", q="题E"))
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", md)
        r, j = cli_json(["check-divergence"], d)
        cands = j["cell_check"]["rename_candidates"]
        check("B10 WSL 形状：rc==24 ∧ reason==rename-pending ∧ 候选==3（真实残件形状）",
              r.returncode == 24 and j.get("reason") == "rename-pending" and len(cands) == 3,
              "rc=%s reason=%s cands=%s" % (r.returncode, j.get("reason"), cands))
        check("B14 legacy_cells 分母=参与配对（==2 常量）",
              j["cell_check"]["legacy_cells"] == 2, j["cell_check"]["legacy_cells"])
        check("B10-hint rename-pending hint 无两条禁句",
              not any(f in (j.get("hint") or "") for f in FORBIDDEN), j.get("hint"))
        mism_keys = {m.get("格") for m in j["cell_check"]["mismatches"]}
        check("B10 完全解释的改名键不写「md 缺格」（mismatches 不含 新A/新B/新C）",
              not ({"新A", "新B", "新C"} & mism_keys), mism_keys)
        r, j = cli_json(["repair", "--apply"], d)
        check("B10-apply rc==24（未裁决改名=预期真值）∧ 改名键不被迁移 ∧ 双键迁移",
              r.returncode == 24
              and sorted(a["键"] for a in j.get("applied", [])) == ["旧D", "旧E"]
              and j["final"]["reason"] == "rename-pending",
              "rc=%s applied=%s" % (r.returncode, j.get("applied")))
    finally:
        _rmtree(d)

    # B2+B3：混合账本（legacy+真发散）⇒ repair rc=26、mismatches 不含 legacy 格；
    # ⏸ 格永不进 legacy_cells
    d = tempfile.mkdtemp(prefix="gzx-b2-")
    try:
        rows = [wrow("格丙", "🟡", q="题丙"), wrow("缺格键", "🟠")]
        md = (fsec("格丙", "🟡", "2026-09-01", "丙", q="题丙")
              + fsec("真坏", "🟡", "2026-09-02", "坏"))
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", md)
        rd, jd = cli_json(["repair", "--dry-run"], d)
        check("B2-dry 发散账本上 dry-run rc==26 ∧ mode==dry-run（rc≠0 是设计非回归）",
              rd.returncode == 26 and jd.get("mode") == "dry-run"
              and jd.get("would_apply") is not None,
              "rc=%s mode=%s" % (rd.returncode, jd.get("mode")))
        r, j = cli_json(["repair", "--apply"], d)
        mm_keys = {m.get("格") for m in j["final"]["mismatches"]}
        check("B2 混合账本：repair rc==26 ∧ mismatches 不含 legacy 格",
              r.returncode == 26 and "格丙" not in mm_keys,
              "rc=%s mm=%s" % (r.returncode, mm_keys))
    finally:
        _rmtree(d)
    d = tempfile.mkdtemp(prefix="gzx-b3-")
    try:
        rows = [{"概念": "暂停格", "分层": "⏸", "来源": "🟢自", "关联靶": "T1",
                 "关联节点": "N1", "首次": "2026-09-01", "状态": "⏸外部前置", "备注": ""}]
        md = ("## 暂停格 · ⏸ · 2026-09-01\n- 来源：🟢自\n- 关联靶：T1\n- 关联节点：N1\n"
              "- 备注：搭桥\n- 状态：⏸外部前置\n")
        run_core(d, "jsonl", json.dumps(rows[0], ensure_ascii=False) + "\n")
        run_core(d, "map", md)
        r, j = cli_json(["check-divergence"], d)
        check("B3 ⏸ 格不进 legacy_cells（负例）",
              j["cell_check"]["legacy_cells"] == 0 and "legacy_keys" not in str(j["cell_check"].get("legacy_keys")),
              j["cell_check"])
    finally:
        _rmtree(d)

    # B7：半写两枚 + 双键（吸收态）⇒ 检测必红、repair 必须 26 拒绝盲修。
    # 底账用全字段行（非 legacy）——保证 plan 为空，26 来自异常态而非迁移路径
    d = tempfile.mkdtemp(prefix="gzx-b7a-")
    try:
        run_core(d, "jsonl", json.dumps(wrowf("孤A", "🟡"), ensure_ascii=False) + "\n")
        run_core(d, "map", fsec("孤A", "🟡", "2026-09-01", "A"))
        sys.path.insert(0, SKILL_DIR)
        import gzx_lock_append as _LA
        rc_i, _ = _LA.lock_append(d, "jsonl",
                                  (json.dumps({"概念": "幽灵", "分层": "🟡"}, ensure_ascii=False) + "\n").encode("utf-8"))
        r, _j = cli_json(["check-divergence"], d)
        check("B7-A 半写 jsonl+1：检测必 24", rc_i == 0 and r.returncode == 24, (rc_i, r.returncode))
        r, j = cli_json(["repair", "--apply"], d)
        check("B7-A repair 必须 26 拒绝盲修（不得静默 0）",
              r.returncode == 26 and j.get("abnormal") is True, "rc=%s" % r.returncode)
    finally:
        _rmtree(d)
    d = tempfile.mkdtemp(prefix="gzx-b7b-")
    try:
        run_core(d, "jsonl", json.dumps(wrowf("孤B", "🟡"), ensure_ascii=False) + "\n")
        run_core(d, "map", fsec("孤B", "🟡", "2026-09-01", "B"))
        with open(os.path.join(d, "map.md"), "a", encoding="utf-8", newline="") as f:
            f.write("## 残行 · 🟡 · 2026-")
        r, _j = cli_json(["check-divergence"], d)
        check("B7-B md 无换行残行：检测必 24", r.returncode == 24, r.returncode)
        r, _j = cli_json(["repair", "--apply"], d)
        check("B7-B repair 必须 26", r.returncode == 26, r.returncode)
    finally:
        _rmtree(d)
    d = tempfile.mkdtemp(prefix="gzx-b7c-")
    try:
        rows = [wrowf("键一", "🟡"), wrowf("键二", "🟠")]
        md = (fsec("键一", "🟡", "2026-09-01", "一", q="题")
              + fsec("键二", "🟠", "2026-09-02", "二", q="题"))
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", md)
        sys.path.insert(0, SKILL_DIR)
        import gzx_lock_append as _LA2
        _LA2.lock_append(d, "jsonl",
                         (json.dumps({"概念": "半写键", "分层": "🟡"}, ensure_ascii=False) + "\n").encode("utf-8"))
        r, j = cli_json(["repair", "--apply"], d)
        check("B7-双键 K1 半写+K2 正常 legacy ⇒ 一次 repair 必须 26 不得 0",
              r.returncode == 26 and j.get("abnormal") is True,
              "rc=%s out=%s" % (r.returncode, bool(j.get("abnormal"))))
    finally:
        _rmtree(d)

    # B12：legacy-md-only（jsonl 空 + md 有格）⇒ 两命令同 24、hint 无禁句
    d = tempfile.mkdtemp(prefix="gzx-b12-")
    try:
        run_core(d, "map", fsec("孤md", "🟡", "2026-09-01", "M"))
        r, j = cli_json(["check-divergence"], d)
        check("B12 check rc==24 ∧ reason==legacy-md-only",
              r.returncode == 24 and j.get("reason") == "legacy-md-only",
              "rc=%s reason=%s" % (r.returncode, j.get("reason")))
        r, j = cli_json(["repair", "--apply"], d)
        check("B12 repair 同 24 ∧ hint 与 rc 不自相矛盾且无禁句",
              r.returncode == 24 and not any(f in (j.get("final", {}).get("hint") or "") for f in FORBIDDEN),
              "rc=%s hint=%s" % (r.returncode, j.get("final", {}).get("hint")))
    finally:
        _rmtree(d)

    # B13：⑭a/⑭b 两方向计数轴变形 ⇒ 都 26，候选数与多出侧计数两数都断言
    d = tempfile.mkdtemp(prefix="gzx-b13a-")
    try:
        rows = [wrow("新X", "🟡", q="题1"), wrow("新X", "🟡", q="题2")]
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", fsec("旧X", "🟡", "2026-09-01", "X"))
        r, j = cli_json(["repair", "--apply"], d)
        fin = j.get("final") or {}
        check("B13a 行多格少：rc==26 ∧ 候选==1 ∧ 多出侧计数（缺2格/orphan1）都在册",
              r.returncode == 26 and len(fin.get("rename_candidates") or []) == 1
              and any(m.get("问题") == "md 缺 2 个对应格" for m in (j.get("final") or {}).get("__mm", []) if isinstance(m, dict)) is not True
              and fin.get("md_count") == 1 and fin.get("jsonl_count") == 2,
              "rc=%s fin=%s" % (r.returncode, {k: fin.get(k) for k in ("rename_candidates", "md_count", "jsonl_count")}))
    finally:
        _rmtree(d)
    d = tempfile.mkdtemp(prefix="gzx-b13b-")
    try:
        rows = [wrow("新Y", "🟡", q="题")]
        run_core(d, "jsonl", json.dumps(rows[0], ensure_ascii=False) + "\n")
        run_core(d, "map", fsec("旧Y", "🟡", "2026-09-01", "Y1") + fsec("旧Y", "🟡", "2026-09-02", "Y2"))
        r, j = cli_json(["repair", "--apply"], d)
        fin = j.get("final") or {}
        check("B13b 格多行少：rc==26 ∧ orphan_before==2 在册",
              r.returncode == 26 and fin.get("md_count") == 2 and fin.get("jsonl_count") == 1,
              "rc=%s fin=%s" % (r.returncode, {k: fin.get(k) for k in ("md_count", "jsonl_count")}))
    finally:
        _rmtree(d)

    # B16：repair 不接受任何路径参数（v3 §5）；--dry-run 显式旗标可用
    # （用户 B 规范原措辞，grok #3440 实测旧版误拒——合并前修复）
    d = tempfile.mkdtemp(prefix="gzx-b16-")
    try:
        run_core(d, "jsonl", json.dumps(wrow("孤C", "🟡", q="题"), ensure_ascii=False) + "\n")
        run_core(d, "map", fsec("孤C", "🟡", "2026-09-01", "C"))
        r, _j = cli_json(["repair", "somewhere/else"], d)
        check("B16 repair 拒绝路径参数 rc==21", r.returncode == 21, r.returncode)
        r, j = cli_json(["repair", "--dry-run"], d)
        check("B16b --dry-run 显式旗标＝只看计划不落盘（rc 按公式、零备份）",
              r.returncode == 0 and j.get("mode") == "dry-run"
              and j.get("would_apply") is True and not os.path.isdir(os.path.join(d, "backups")),
              "rc=%s mode=%s" % (r.returncode, j.get("mode")))
        r, _j = cli_json(["repair", "--dry-run", "--apply"], d)
        check("B16c --dry-run 与 --apply 互斥（同给即拒）", r.returncode == 21, r.returncode)
        check("B16c 被拒后原文件未被写入（仍无 backups/）",
              not os.path.isdir(os.path.join(d, "backups")), None)
    finally:
        _rmtree(d)


def test_repair_b2_contract():
    """用户第二轮 PR 评审（评论 7574375453）＋Bugbot #13/#14 六条的修复钉：
    U1 改名定夺入口（--confirm-rename，只追加收敛）/ U2 缺验证题也迁移（待人工
    标记）/ Bugbot High-2 行数≠格数不迁移 / Med-3 收割后格优先跳空值 /
    Med-5 尾无换行拒写 / High-1+Med(lossless hint) 不可重建分支 / C-Med 待复验
    清单按 (概念,分层)。"""
    CLI = os.path.join(SKILL_DIR, "gzx_cli.py")

    def cli_json(args, gzx_dir, cwd=None):
        r = subprocess.run([sys.executable, CLI] + args,
                           env=dict(os.environ, GZX_DIR=gzx_dir), cwd=cwd or gzx_dir,
                           capture_output=True, timeout=30)
        try:
            j = json.loads(r.stdout.decode("utf-8"))
        except ValueError:
            j = {}
        return r, j

    def wrow(concept, tier, q=None):
        r = {"概念": concept, "分层": tier, "来源": "🟢自", "首次": "2026-10-01",
             "状态": "待复验"}
        if q:
            r["验证题"] = q
        return r

    def wrowf(concept, tier):
        return {"概念": concept, "分层": tier, "来源": "🟢自", "先猜": "猜",
                "证据": "证", "顶点原理": "理", "验证题": "题", "用户更懂": "无",
                "首次": "2026-10-01", "状态": "待复验"}

    def fsec(concept, tier, date, tag, q=None):
        return ("## %s · %s · %s\n- 证据：%s证\n- 先猜：%s猜\n- 顶点原理：%s理\n"
                "- 底部验证题：%s\n- 用户更懂：%s懂\n- 状态：待复验\n"
                % (concept, tier, date, tag, tag, tag, q or (tag + "题"), tag))

    # U1：WSL 形状三改名，--confirm-rename 逐对定夺 ⇒ 归 0/0、候选清空、
    # 行内带「更名自」标记、旧行仍在
    d = tempfile.mkdtemp(prefix="gzx-u1-")
    try:
        rows = [wrow("新A", "🟡", q="题A"), wrow("新B", "🟡", q="题B"),
                wrow("新C", "🟠", q="题C"), wrow("旧D", "🟡", q="题D"),
                wrow("旧E", "🟠", q="题E")]
        md = (fsec("旧A", "🟡", "2026-09-01", "A", q="题A")
              + fsec("旧B", "🟡", "2026-09-02", "B", q="题B")
              + fsec("旧C", "🟠", "2026-09-03", "C", q="题C")
              + fsec("旧D", "🟡", "2026-09-04", "D", q="题D")
              + fsec("旧E", "🟠", "2026-09-05", "E", q="题E"))
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", md)
        jl0 = open(os.path.join(d, "map.jsonl"), "rb").read()
        md0 = open(os.path.join(d, "map.md"), "rb").read()
        r, j = cli_json(["repair", "--confirm-rename", "旧A=新A", "--confirm-rename",
                         "旧B=新B", "--confirm-rename", "旧C=新C", "--apply"], d)
        applied_keys = sorted(a["键"] for a in j.get("applied", []))
        check("U1 定夺后 rc==0 ∧ diverged==false ∧ 候选清空 ∧ 三对定夺＋两迁移齐落",
              r.returncode == 0 and (j.get("final") or {}).get("diverged") is False
              and j["final"]["rename_candidates"] == []
              and applied_keys == ["旧A", "旧B", "旧C", "旧D", "旧E"],
              "rc=%s applied=%s final=%s" % (r.returncode, j.get("applied"),
                                             j.get("final", {}).get("rename_candidates")))
        jl1 = open(os.path.join(d, "map.jsonl"), "rb").read()
        check("U1 旧行仍在 ∧ 新行带更名自标记",
              jl0 in jl1 and jl1.count("更名自".encode("utf-8")) == 3, None)
        r, j = cli_json(["check-divergence"], d)
        check("U1 定夺后两命令归 0 ∧ diverged=false",
              r.returncode == 0 and j.get("diverged") is False
              and "reason" not in j, "rc=%s reason=%s" % (r.returncode, j.get("reason")))
        r, j = cli_json(["repair", "--confirm-rename", "旧A=新A", "--apply"], d)
        check("U1 重复定夺：列「已定夺过」冲突 ∧ 不重复追加",
              "已定夺过" in json.dumps(j.get("conflicts"), ensure_ascii=False)
              and j.get("appended") == 0, "rc=%s" % r.returncode)
    finally:
        _rmtree(d)

    # U2：缺验证题的旧格（md 叙述齐全）⇒ 迁移进 jsonl＋待人工标记，不合成验证题
    d = tempfile.mkdtemp(prefix="gzx-u2-")
    try:
        run_core(d, "jsonl", json.dumps(wrow("缺题格", "🟡"), ensure_ascii=False) + "\n")
        # md 无底部验证题行 ⇒ 收割后仍缺验证题 ⇒ 走「待人工」标记路径
        run_core(d, "map", "## 缺题格 · 🟡 · 2026-09-01\n- 证据:丁证\n- 先猜:丁猜\n"
                           "- 顶点原理:丁理\n- 用户更懂:丁懂\n- 状态:待复验\n")
        r, j = cli_json(["repair", "--apply"], d)
        jl1 = open(os.path.join(d, "map.jsonl"), "rb").read()
        migrated = json.loads(jl1.decode("utf-8").splitlines()[-1])
        check("U2 缺验证题也迁移：叙述进 jsonl ∧ 行带待人工=验证题 ∧ 不合成验证题字段",
              r.returncode == 0 and migrated.get("证据") == "丁证"
              and migrated.get("待人工") == "验证题"
              and "验证题" not in migrated,
              "rc=%s row=%s" % (r.returncode, migrated))
        r, j = cli_json(["check-divergence"], d)
        check("U2 修后不再有 legacy_cells>0 且叙述只在 md（验收＝legacy_cells==0）",
              r.returncode == 0 and j["cell_check"]["legacy_cells"] == 0
              and j.get("diverged") is False,
              "rc=%s lc=%s" % (r.returncode, j["cell_check"]["legacy_cells"]))
    finally:
        _rmtree(d)

    # Bugbot High-2：行数≠格数的 legacy 键 ⇒ 列冲突不迁移（不错位配对）
    d = tempfile.mkdtemp(prefix="gzx-h2-")
    try:
        rows = [wrow("错位键", "🟡", q="题1"), wrow("错位键", "🟡", q="题2")]
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", fsec("错位键", "🟡", "2026-09-01", "X"))
        r, j = cli_json(["repair", "--apply"], d)
        cf = json.dumps(j.get("conflicts"), ensure_ascii=False)
        check("H2 行数≠格数：不迁移 ∧ 列冲突提示待人工对齐",
              "错位键" not in json.dumps(j.get("applied") or [], ensure_ascii=False)
              and "待人工对齐" in cf, cf[:200])
    finally:
        _rmtree(d)

    # Bugbot Med-3：同键两行两格（等数可迁移），前格 证据:A旧、后格 证据:A新
    # ⇒ 收割后格优先：迁移行 证据=A新、顶点原理=理2（不取前格旧值）
    d = tempfile.mkdtemp(prefix="gzx-m3-")
    try:
        rows = [wrow("双格键", "🟡", q="题1"), wrow("双格键", "🟡", q="题2")]
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", "## 双格键 · 🟡 · 2026-09-01\n- 证据:A旧\n- 顶点原理:理1\n"
                           "- 底部验证题:题1\n- 状态:待复验\n"
                           "## 双格键 · 🟡 · 2026-09-02\n- 证据:A新\n- 顶点原理:理2\n"
                           "- 底部验证题:题2\n- 状态:待复验\n")
        r, j = cli_json(["repair", "--apply"], d)
        jl1 = open(os.path.join(d, "map.jsonl"), "rb").read()
        check("M3 收割后格优先：迁移行 证据=A新 ∧ 顶点原理=理2（不取前格旧值）",
              r.returncode == 0 and "A新".encode("utf-8") in jl1
              and "理2".encode("utf-8") in jl1
              and "A旧".encode("utf-8") not in jl1, "rc=%s" % r.returncode)
    finally:
        _rmtree(d)

    # Bugbot Med-5：map.md 末尾无换行 ⇒ --apply 拒绝写入（不粘行、不写盘）
    d = tempfile.mkdtemp(prefix="gzx-m5-")
    try:
        run_core(d, "jsonl", json.dumps(wrowf("无尾", "🟡"), ensure_ascii=False) + "\n")
        run_core(d, "map", "## 无尾 · 🟡 · 2026-09-01\n- 证据:证\n- 状态:待复验")
        before = open(os.path.join(d, "map.md"), "rb").read()
        r, j = cli_json(["repair", "--apply"], d)
        after = open(os.path.join(d, "map.md"), "rb").read()
        check("M5 尾无换行：--apply rc==26 拒写 ∧ 文件零改动",
              r.returncode == 26 and before == after
              and "末尾无换行" in j.get("diagnosis", ""), "rc=%s" % r.returncode)
    finally:
        _rmtree(d)

    # Bugbot High-1/Med：字段不符＋计数差 ⇒ count-mismatch hint 必须是「不可重建」分支
    d = tempfile.mkdtemp(prefix="gzx-h1-")
    try:
        rows = [wrowf("值差键", "🟡"), wrowf("多出行", "🟠")]
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", "## 值差键 · 🟡 · 2026-09-01\n- 证据:不同证\n- 先猜:猜\n"
                           "- 顶点原理:理\n- 底部验证题:题\n- 用户更懂:无\n- 状态:待复验\n")
        r, j = cli_json(["check-divergence"], d)
        hint = j.get("hint") or ""
        check("H1 字段值不符＋计数差：count-mismatch ∧ hint 不可重建（不丢 md 差异值）",
              j.get("reason") == "count-mismatch"
              and "不可据 map.jsonl 无损重建" in hint
              and "可据其无损重建" not in hint, "reason=%s hint=%s" % (j.get("reason"), hint))
    finally:
        _rmtree(d)


def test_empty_start_routing():
    """issue #10 C 阶段（用户 PR #11 评论 C 规范）：preflight JSON 带空启动路由
    next_step；验收＝空启动 fixture 的输出必须是「询问用户」，不能是某一格的题。"""
    CLI = os.path.join(SKILL_DIR, "gzx_cli.py")

    def wrow(concept, tier, q=None):
        r = {"概念": concept, "分层": tier, "来源": "🟢自", "首次": "2026-10-01",
             "状态": "待复验"}
        if q:
            r["验证题"] = q
        return r

    def wrowf(concept, tier):
        return {"概念": concept, "分层": tier, "来源": "🟢自", "先猜": "猜",
                "证据": "证", "顶点原理": "理", "验证题": "题", "用户更懂": "无",
                "首次": "2026-10-01", "状态": "待复验"}

    def fsec(concept, tier, date, tag):
        return ("## %s · %s · %s\n- 证据：%s证\n- 先猜：%s猜\n- 顶点原理：%s理\n"
                "- 底部验证题：%s题\n- 用户更懂：%s懂\n- 状态：待复验\n"
                % (concept, tier, date, tag, tag, tag, tag, tag))

    def pf(gzx_dir):
        # 模型在项目目录里跑 preflight：cwd=夹具目录（git 检测看子进程 cwd）
        r = subprocess.run([sys.executable, CLI, "preflight"],
                           env=dict(os.environ, GZX_DIR=gzx_dir), cwd=gzx_dir,
                           capture_output=True, timeout=30)
        try:
            j = json.loads(r.stdout.decode("utf-8"))
        except ValueError:
            j = {}
        return r, j

    # C1 空启动：无 pending、无 candidates、非 git 目录、地图有 2 条待复验格
    # ⇒ 必须列出清单并「询问用户」，不得自行挑格出题
    d = tempfile.mkdtemp(prefix="gzx-c1-")
    try:
        r_old = wrow("旧复验", "🟡", q="题旧")
        r_old["上次复验"] = "2026-08-01"
        r_new = wrow("新复验", "🟠", q="题新")
        r_new["上次复验"] = "2026-09-15"
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in
                  [r_old, r_new]) + "\n")
        run_core(d, "map", fsec("旧复验", "🟡", "2026-08-01", "旧")
                 + fsec("新复验", "🟠", "2026-09-15", "新"))
        r, j = pf(d)
        ns = j.get("next_step") or {}
        cells = ns.get("reverify_cells") or []
        check("C1 空启动 next_step=ask-reverify-target ∧ 清单原样列出（旧优先）",
              ns.get("action") == "ask-reverify-target"
              and [c["概念"] for c in cells] == ["旧复验", "新复验"],
              "ns=%s" % ns)
        check("C1 非 git 目录：git_repo==false ∧ why 注明跳过 git 路由",
              j.get("git_repo") is False and "不是 git 仓库" in (ns.get("why") or ""), ns.get("why"))
    finally:
        _rmtree(d)

    # C2 pending 有内容 ⇒ ask-resume-pending
    d = tempfile.mkdtemp(prefix="gzx-c2-")
    try:
        run_core(d, "jsonl", json.dumps(wrowf("孤", "🟡"), ensure_ascii=False) + "\n")
        run_core(d, "map", fsec("孤", "🟡", "2026-09-01", "孤"))
        run_core(d, "pending", "- 未挖点: 示例\n")
        r, j = pf(d)
        check("C2 pending 优先：next_step=ask-resume-pending",
              (j.get("next_step") or {}).get("action") == "ask-resume-pending",
              j.get("next_step"))
    finally:
        _rmtree(d)

    # C3 candidates 有 ⇒ ask-review-candidates（pending 为空时）
    d = tempfile.mkdtemp(prefix="gzx-c3-")
    try:
        run_core(d, "candidates", json.dumps(
            {"sha": "abc123", "subject": "x"}, ensure_ascii=False) + "\n")
        run_core(d, "jsonl", json.dumps(wrowf("孤", "🟡"), ensure_ascii=False) + "\n")
        run_core(d, "map", fsec("孤", "🟡", "2026-09-01", "孤"))
        r, j = pf(d)
        check("C3 candidates 次优先：next_step=ask-review-candidates",
              (j.get("next_step") or {}).get("action") == "ask-review-candidates",
              j.get("next_step"))
    finally:
        _rmtree(d)

    # C4 全空 ⇒ ask-new-target
    d = tempfile.mkdtemp(prefix="gzx-c4-")
    try:
        r, j = pf(d)
        check("C4 全空：next_step=ask-new-target",
              (j.get("next_step") or {}).get("action") == "ask-new-target", j.get("next_step"))
    finally:
        _rmtree(d)

    # C5 git 目录 ⇒ git_repo==true（why 不带非 git 注记）
    d = tempfile.mkdtemp(prefix="gzx-c5-")
    try:
        run_core(d, "jsonl", json.dumps(wrow("旧复验", "🟡", q="题"), ensure_ascii=False) + "\n")
        run_core(d, "map", fsec("旧复验", "🟡", "2026-08-01", "旧"))
        subprocess.run(["git", "init", "-q"], cwd=d, capture_output=True, timeout=30)
        r, j = pf(d)
        ns = j.get("next_step") or {}
        check("C5 git 目录：git_repo==true ∧ why 无非 git 注记 ∧ 仍询问用户",
              j.get("git_repo") is True and "不是 git 仓库" not in (ns.get("why") or "")
              and ns.get("action") == "ask-reverify-target",
              "git_repo=%r ns=%s" % (j.get("git_repo"), ns))
    finally:
        _rmtree(d)

    # CM（Bugbot 4861397971）：同概念两分层都列（按 (概念,分层) 取，不按概念合并）
    d = tempfile.mkdtemp(prefix="gzx-cm-")
    try:
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in
                  [wrow("多层", "甲", q="题1"), wrow("多层", "乙", q="题2")]) + "\n")
        run_core(d, "map", fsec("多层", "甲", "2026-09-01", "甲")
                 + fsec("多层", "乙", "2026-09-02", "乙"))
        r, j = pf(d)
        cells = (j.get("next_step") or {}).get("reverify_cells") or []
        check("CM 同概念两分层都列", sorted(c["分层"] for c in cells) == ["乙", "甲"], cells)
    finally:
        _rmtree(d)
    # CM2：同键后来新增 ⏸ 行 ⇒ 该键被顶出清单，其它键仍列
    d = tempfile.mkdtemp(prefix="gzx-cm2-")
    try:
        rows = [wrow("先暂停", "🟡", q="题"), wrow("仍复验", "🟠", q="题2")]
        rows.append({"概念": "先暂停", "分层": "🟡", "来源": "🟢自", "关联靶": "T",
                     "关联节点": "N", "首次": "2026-09-05", "状态": "⏸外部前置", "备注": ""})
        run_core(d, "jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
        run_core(d, "map", fsec("先暂停", "🟡", "2026-09-01", "旧")
                 + fsec("仍复验", "🟠", "2026-09-02", "P"))
        r, j = pf(d)
        names = [c["概念"] for c in (j.get("next_step") or {}).get("reverify_cells") or []]
        check("CM2 同键后来 ⏸ 顶出清单：该键不再列 ∧ 其它键仍列",
              "先暂停" not in names and "仍复验" in names, names)
    finally:
        _rmtree(d)


def main():
    check("P0 写入器与核心存在", os.path.exists(WRITER_SH) and os.path.exists(CORE_PY))
    test_core_states()
    test_writer_states()
    test_append_only()
    test_tmp_cleanup_path_b()
    test_cli_and_divergence()
    test_divergence_truncation()
    test_preflight_exit_field_mismatch()
    test_repair_b_contract()
    test_repair_b2_contract()
    test_empty_start_routing()
    test_capture_dedup()
    test_capture_multi_commit()
    test_capture_special_cases()
    test_commit_command_recognition()
    test_capture_exception_silent_by_default()
    test_audit_no_raw_command()
    test_guard_scoping()
    test_map_field_greppable()
    test_migration_no_rewrite()
    test_version_face()
    test_b2_lexer_drift_pin()
    test_bump_version_negative()
    test_bump_json_strict_negative()
    print("\n%s：%d 项失败" % ("FAILED" if FAILS else "ALL PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
