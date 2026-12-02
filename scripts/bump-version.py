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

import json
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
    # P2 检查拦下后补齐。GPT PR#9 P2：正则只数「值形合法」的 version 字段——
    # 重复键里混一个非法值（如 "version": 42）会漏过计数，而 json.loads 取
    # 最后一个重复键，改写后文件的真实版本仍是非法值 ⇒ 校验必须走严格解析：
    # ① 重复键任何层级都拒；② plugin.json 根对象 / marketplace 匹配条目的
    # version 必须是 x.y.z 字符串；③ 文本面恰一处 version 字段且与解析值一致
    # （替换位置可对上）。任一不满足即整体退出、零写入。
    plans_json = []
    pj_name = None
    for name, rel in JSON_SITES:
        path = os.path.join(repo, rel)
        if not os.path.isfile(path):
            sys.stderr.write("fail-closed：%s 站点文件不存在: %s\n" % (name, path))
            return 1
        with open(path, encoding="utf-8", newline="") as f:
            data = f.read()

        def _no_dup_keys(pairs):
            seen = set()
            for k, _v in pairs:
                if k in seen:
                    raise ValueError("重复键 %r" % k)
                seen.add(k)
            return dict(pairs)

        try:
            obj = json.loads(data, object_pairs_hook=_no_dup_keys)
        except ValueError as e:
            sys.stderr.write("fail-closed：%s JSON 严格解析失败: %s\n" % (name, e))
            return 1

        if name == "plugin.json":
            if not isinstance(obj, dict) or not isinstance(obj.get("version"), str) \
                    or not re.fullmatch(r"\d+\.\d+\.\d+", obj["version"]):
                sys.stderr.write("fail-closed：%s 根对象 version 必须是 x.y.z 字符串\n"
                                 % name)
                return 1
            pj_name = obj.get("name")
        else:
            plugs = obj.get("plugins") if isinstance(obj, dict) else None
            matches = [p for p in (plugs or [])
                       if isinstance(p, dict) and p.get("name") == pj_name]
            if pj_name is None or len(matches) != 1:
                sys.stderr.write(
                    "fail-closed：%s 按 plugin.json name=%r 定位到 %d 个条目（期望 1）\n"
                    % (name, pj_name, len(matches)))
                return 1
            mv = matches[0].get("version")
            if not isinstance(mv, str) or not re.fullmatch(r"\d+\.\d+\.\d+", mv):
                sys.stderr.write("fail-closed：%s 匹配条目 version 必须是 x.y.z 字符串\n"
                                 % name)
                return 1

        text_fields = re.findall(r'"version"\s*:', data)
        if len(text_fields) != 1:
            sys.stderr.write(
                "fail-closed：%s 文本面 version 字段命中 %d 处（期望 1，多字段请手工消歧）\n"
                % (name, len(text_fields)))
            return 1
        m = _VERSION_VALUE_RE.search(data)
        old_text = m.group(0) if m else None
        parsed_ver = obj["version"] if name == "plugin.json" else mv
        if old_text is None or \
                re.search(r'"(\d+\.\d+\.\d+)"', old_text).group(1) != parsed_ver:
            sys.stderr.write("fail-closed：%s 文本面与解析值不一致（%r vs %r）\n"
                             % (name, old_text, parsed_ver))
            return 1
        new_val = '"version": "%s"' % version[1:]
        if old_text != new_val:
            plans_json.append((name, path, old_text, new_val))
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
