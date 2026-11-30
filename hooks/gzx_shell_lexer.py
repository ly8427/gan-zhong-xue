#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gzx_shell_lexer.py — 守卫与提交捕获共享的 shell 词法底座（board #130 rev3 B2）。

定位：叶子模块（本文件不 import gzx-guard / gzx-capture，两侧都 import 它）。
单一来源的内容：
  * 粘连标点拆分表与拆分函数（`);` 这类 punctuation_chars 连并词元的拆分——
    grok #3054/#3059、dsh #3055 §5-4 三次现形的共同解，此前只有 capture 一侧有表，
    守卫侧靠自己的最长匹配派生，两侧清单漂移无测试可见）；
  * capture 侧的 shell 切词（shlex posix + 冒号接回 + 粘连拆分），整段迁入；
  * 命令分隔符 / shell 保留字 / 重定向操作符的规范集（capture 分段用）。
守卫侧的判定层词法（Token 对象、引号栈、subst/quoted 标注）是守卫专属，留在
gzx-guard.py；但守卫自检会断言本模块的复合操作符表被守卫 _OPS 的最长匹配覆盖
（见 test-gzx-invariants 的 B2 漂移钉）——两侧清单从此漂移即红。
"""

import shlex

# ── 规范集（capture 分段用；与守卫判定集语义不同，勿混用）──
_CMD_SEPARATORS = {"&&", "||", "|", "|&", ";", ";;", "&", "\n", "(", ")", "{", "}"}
_SHELL_RESERVED = {"if", "then", "else", "elif", "fi", "for", "while", "until", "do",
                   "done", "case", "esac", "in", "function", "time", "!", "{", "}",
                   "[[", "]]", "coproc", "select"}
_REDIRECT_OPS = {">", ">>", "<", ">|", "<&", ">&", "&>", "&>>", "<>"}
_ALL_BOUNDARIES = _CMD_SEPARATORS | _SHELL_RESERVED | _REDIRECT_OPS
_PUNCT_SET = set("();<>|&\n")
# 全标点粘连词元的拆分表：已知复合操作符最长匹配，其余拆单字符。
_GLUED_COMPOUND = ("&&", "||", "|&", "&>>", "&>", ">>", ">|", "<>", ">&",
                   "<<<", "<<", ";;")


def split_glued_punct(tok):
    """全标点词元 → 复合操作符最长匹配 + 单字符；含非标点字符的词元原样返回。"""
    if tok in _ALL_BOUNDARIES:
        return [tok]
    if not tok or any(c not in _PUNCT_SET for c in tok):
        return [tok]
    out = []
    i = 0
    while i < len(tok):
        for op in _GLUED_COMPOUND:
            if tok.startswith(op, i):
                out.append(op)
                i += len(op)
                break
        else:
            out.append(tok[i])
            i += 1
    return out


def lex_words(cmd):
    """shell 切词（posix：引号内不外泄成结构符），并接回被切开的冒号。
    返回词元字符串列表；不可解析返回 None。

    已知语义偏差（L3，冷agent PR#8）：冒号接回**不检查原始空白**——shlex 切词后
    空白信息已丢，`echo a: b` 会被并成 `['echo', 'a:b']`（真 bash 是两个参数）。
    这是从 capture 原实现原样迁入的既有行为：capture 只按 head 词判 git commit，
    从无现实命中；但**不要把本函数复用到依赖参数边界的场景**（守卫判定层用的是
    自己的 Token 词法，不用这里）。"""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars="();<>|&\n")
        lex.whitespace_split = False
        lex.whitespace = " \t\r"
        lex.commenters = ""
        lex.wordchars += "$"
        raw = list(lex)
    except ValueError:
        return None
    merged = []
    i = 0
    n = len(raw)
    while i < n:
        tok = raw[i]
        if (tok == ":" and merged and merged[-1] not in _ALL_BOUNDARIES
                and i + 1 < n and raw[i + 1] not in _ALL_BOUNDARIES):
            merged[-1] = merged[-1] + ":" + raw[i + 1]
            i += 2
            continue
        merged.append(tok)
        i += 1
    final = []
    for tok in merged:
        final.extend(split_glued_punct(tok))
    return final
