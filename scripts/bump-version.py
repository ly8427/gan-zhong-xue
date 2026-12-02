#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bump-version.py — 版本号一键同步（board #130 rev3 C2 / gemini 文档 2.3）。

用法：
  python scripts/bump-version.py [--repo ROOT] [VERSION]

VERSION 缺省 = 从 CHANGELOG 首段解析的权威版本（单一真相源；禁 未发布/Unreleased/draft）。
同步集 = hooks/gzx_version_sites.py 的 VERSION_SITES 七锚点站点（锚点行内的 vX.Y.Z 标签）
       + JSON_SITES 插件元数据两件（.claude-plugin/plugin.json、marketplace.json，无 v 前缀）。
matcher.json **不在同步集**（version_exemption 豁免在案，待实测配置快照）；
invariants 有负例钉「bump 后 matcher.json 字节不变」。

只替换锚点行内的版本标签；行尾与文件其余字节保持原样（splitlines(keepends)，
newline="" 写回）；锚点行恰 1 处（fail-closed，多/少命中即报错退出）。"""

import os
import re
import sys

# Windows CI/控制台可能是 cp1252：打印中文锚点行（如「机制层（」）即 UnicodeEncodeError
# （与 guard selftest / 两套测试的同类修复同源）。输出强制 UTF-8，与控制台无关。
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "hooks"))
from gzx_version_sites import (  # noqa: E402
    VERSION_SITES, JSON_SITES, MATCHER_RELPATH, authoritative_version,
)

_TAG_RE = re.compile(r"v\d+\.\d+\.\d+")
_VERSION_VALUE_RE = re.compile(r'"version"\s*:\s*"\d+\.\d+\.\d+"')


def main(argv):
    if "--repo" in argv:
        i = argv.index("--repo")
        if i + 1 >= len(argv):
            sys.stderr.write("usage: bump-version.py [--repo ROOT] [VERSION]\n"
                             "--repo 需要一个值\n")
            return 2
        repo = os.path.abspath(argv[i + 1])
        rest = argv[:i] + argv[i + 2:]
    else:
        repo = os.path.abspath(".")
        rest = argv
    version = rest[0] if rest else authoritative_version(repo)
    if not _TAG_RE.fullmatch(version):
        sys.stderr.write("版本号形状不对: %r（期望 vX.Y.Z）\n"
                         "usage: bump-version.py [--repo ROOT] [VERSION]\n" % version)
        return 2

    # 阶段 1：全部站点只读校验 + 预备替换（GPT PR#8 P2：验证全部成功才动笔——
    # 旧实现逐站边验边写，后站 fail-closed 时前站已被改，仓库残留不一致的版本元数据）
    plans = []
    for name, rel, anchor, depth in VERSION_SITES:
        path = os.path.join(repo, rel)
        if not os.path.isfile(path):
            sys.stderr.write("fail-closed：%s 站点文件不存在: %s\n" % (name, path))
            return 1
        with open(path, encoding="utf-8", newline="") as f:
            data = f.read()
        lines = data.splitlines(keepends=True)
        hits = [i for i, ln in enumerate(lines[:depth]) if anchor in ln]
        if len(hits) != 1:
            sys.stderr.write("fail-closed：%s 锚点命中 %d 行（期望 1）\n" % (name, len(hits)))
            return 1
        i = hits[0]
        # 冷agent M3：锚点行内只允许恰一个 vX.Y.Z 标签——多个（历史引用/兼容标注）
        # 时 fail-closed 报错退出，禁止无差别重写全部标签（会把历史引用静默改成权威版本）。
        tag_count = len(_TAG_RE.findall(lines[i]))
        if tag_count != 1:
            sys.stderr.write("fail-closed：%s 锚点行含 %d 个版本标签（期望恰 1，多标签请手工消歧）: %r\n"
                             % (name, tag_count, lines[i].strip()[:90]))
            return 1
        new_line, n = _TAG_RE.subn(version, lines[i])
        if n == 0:
            sys.stderr.write("fail-closed：%s 锚点行无版本标签: %r\n" % (name, lines[i]))
            return 1
        if new_line != lines[i]:
            plans.append((name, path, lines, i, new_line))
        print("%-26s %s" % (name, new_line.strip()[:70]))

    # 阶段 1b：插件元数据两件（PR#9：首版工具漏掉它们，v1.2.1 发布被集成套件
    # P2 检查拦下后补齐）。两件必须 == 权威值（无 v 前缀）；值形恰 1 处，
    # 多 version 字段 fail-closed 请手工消歧（同 M3 精神）。
    plans_json = []
    for name, rel in JSON_SITES:
        path = os.path.join(repo, rel)
        if not os.path.isfile(path):
            sys.stderr.write("fail-closed：%s 站点文件不存在: %s\n" % (name, path))
            return 1
        with open(path, encoding="utf-8", newline="") as f:
            data = f.read()
        hits = _VERSION_VALUE_RE.findall(data)
        if len(hits) != 1:
            sys.stderr.write("fail-closed：%s version 值命中 %d 处（期望 1）: %r\n"
                             % (name, len(hits), hits[:3]))
            return 1
        new_val = '"version": "%s"' % version[1:]
        if hits[0] != new_val:
            plans_json.append((name, path, hits[0], new_val))
        print("%-26s %s" % (name, new_val))

    # 阶段 2：全部校验通过，统一写回
    changed = 0
    for name, path, lines, i, new_line in plans:
        lines[i] = new_line
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("".join(lines))
        changed += 1
    for name, path, old_val, new_val in plans_json:
        with open(path, encoding="utf-8", newline="") as f:
            data = f.read()
        data = data.replace(old_val, new_val, 1)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(data)
        changed += 1

    print("matcher.json 不在同步集（version_exemption 豁免在案，见 hooks/matcher.json）")
    print("done: version=%s, %d/%d 站点有改动"
          % (version, changed, len(VERSION_SITES) + len(JSON_SITES)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
