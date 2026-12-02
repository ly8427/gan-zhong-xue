#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gzx_version_sites.py — 版本站点单一来源（board #130 rev3 C2 / gemini 文档 2.3）。

test-gzx-invariants.py 的版本面断言与 scripts/bump-version.py 共用本清单，
不再各抄一份。权威版本 = CHANGELOG.md 首个 `## vX.Y.Z` 行（禁 未发布/Unreleased/draft）。

matcher.json 有意不在清单内：version_exemption 豁免在案（`1.0.9-UNVERIFIED` 是
待实测配置快照，不随机制版本走；board #130 C1 / thread #80 D4）。
bump-version.py 的同步集 = 本清单七站点 + JSON_SITES 插件元数据两件
（PR#9 补：集成套件 P2 要求两件 == 权威值——首版工具漏掉它们，v1.2.1 发布
被 P2 拦下后补齐）；bump 后 hooks/matcher.json 字节不变（invariants 有负例钉）。"""

import os
import re

CHANGELOG_RELPATH = os.path.join("CHANGELOG.md")
MATCHER_RELPATH = os.path.join("hooks", "matcher.json")

# (站点名, 相对路径, 头注锚点, 头区扫描深度)——锚点恰命中 1 行，行内含 vX.Y.Z 标签
VERSION_SITES = [
    ("SKILL.md", os.path.join("skills", "gan-zhong-xue", "SKILL.md"),
     "# 干中学 (Learning by Doing)", 30),
    ("gzx-append.sh", os.path.join("skills", "gan-zhong-xue", "gzx-append.sh"),
     "# gzx-append.sh —", 5),
    ("gzx_lock_append.py", os.path.join("skills", "gan-zhong-xue", "gzx_lock_append.py"),
     "gzx-lock-append.py —", 5),
    ("gzx-capture.py", os.path.join("hooks", "gzx-capture.py"), "gzx-capture.py —", 5),
    ("test-gzx-integration.py", os.path.join("hooks", "test-gzx-integration.py"),
     "test-gzx-integration.py —", 5),
    ("test-gzx-invariants.py", os.path.join("hooks", "test-gzx-invariants.py"),
     '"""test-gzx-invariants.py —', 5),
    ("README.md", "README.md", "## 机制层（", 60),
]

# 插件发布元数据两件（集成套件 P2：两件互等且 == CHANGELOG 权威值，无 v 前缀）。
# 值形要求恰 1 处 "version"："x.y.z"——多 version 字段时 bump fail-closed（同 M3 精神）。
JSON_SITES = [
    ("plugin.json", os.path.join(".claude-plugin", "plugin.json")),
    ("marketplace.json", os.path.join(".claude-plugin", "marketplace.json")),
]

_VERSION_HEAD_RE = re.compile(r"^## (v\d+\.\d+\.\d+)\b")


def authoritative_version(repo_root):
    """从 CHANGELOG 首段解析权威版本；不可解析（未发布/无版本行）⇒ ValueError（fail-closed）。"""
    path = os.path.join(repo_root, CHANGELOG_RELPATH)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for ln in text.splitlines():
        if ln.startswith("## "):
            m = _VERSION_HEAD_RE.match(ln)
            if not m or re.search(r"未发布|Unreleased|draft", ln, re.I):
                raise ValueError("CHANGELOG 首段不可解析为权威版本: %r" % ln)
            return m.group(1)
    raise ValueError("CHANGELOG 无任何 ## 版本行")
