#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gzx_cli.py — gan-zhong-xue 聚合 CLI（v1.2.0）。

将第 -1 步多条碎命令与第 3 步双写/校验收进确定性 Python 接口：
  preflight         初始化目录与写入器、读取 pending/candidates/map.jsonl 摘要、检测双地图发散
                    （发散时退出码 24，与 check-divergence 同契约——issue #10）
  cell <概念>       读取指定概念的最新 jsonl 记录与 map.md 对应段落
                    （同概念跨多分层时报歧义退出码 25；cell <概念> <分层> 精确取格）
  save-cell         校验 stdin JSON 并经同一把锁互斥追加到 map.jsonl 与 map.md
                    （单写者互斥；非跨文件事务原子，见 gzx_lock_append.py 模块头）
  pending-add       从 stdin 追加到 pending.md（走写入器锁）
  pending-clear     锁内清空 pending.md
  check-divergence  按 (概念,分层) 将 map.jsonl 行与 map.md 格逐位配对、逐字段
                    比对渲染面（重建+diff，D2 发散检测；计数/字段/孤立格均报；
                    旧格式格(legacy)信息性归类、疑似改名单列候选——issue #10 B）
  repair [--dry-run|--apply]
                    旧格式笔记一次性受控迁移（board #136 v3 定稿）：不带参数或
                    --dry-run 只打印计划；--apply 先备份（数据目录 backups/
                    0700，UTC 时间戳命名）
                    →每键合成全字段行→与 save-cell 同型成对追加（jsonl +1 行、
                    md +1 格，旧格原样保留），收尾复算发散。不重写任何已有内容；
                    不合成 ABSTAIN（缺先猜/验证题的键列冲突待人工）；不接受任何
                    路径参数。rc 由 (残余, diverged) 公式定：0 成功/零改动、
                    21 用法/IO/备份失败（原语 23 映射 21）、24 发散待人工定夺
                    （改名未裁决/legacy-md-only 预期真值）、26 有冲突或异常态
                    （计划为空却有残余＝半写嫌疑，拒绝盲修）
"""

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
if SKILL_DIR not in sys.path:
    sys.path.insert(0, SKILL_DIR)

from gzx_lock_append import (
    _normalize_dir,
    find_git_bash,
    lock_append,
    lock_append_map_pair,
    lock_truncate,
)

ABSTAIN = "因隐私约束未保存原文"


def _gzx_dir():
    raw = os.environ.get("GZX_DIR") or os.path.expanduser("~/.gan-zhong-xue")
    return _normalize_dir(raw)


def _today():
    return time.strftime("%Y-%m-%d", time.localtime())


def _single_line(val):
    if val is None:
        return ""
    return re.sub(r"[\r\n]+", " ", str(val)).strip()


def _read_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def _parse_jsonl(path):
    rows = []
    bad = 0
    total_nonempty = 0
    for ln in _read_lines(path):
        s = ln.strip()
        if not s:
            continue
        total_nonempty += 1
        try:
            obj = json.loads(s)
            if isinstance(obj, dict):
                rows.append(obj)
            else:
                bad += 1
        except ValueError:
            bad += 1
    return rows, bad, total_nonempty


def _count_md_cells(path):
    return sum(1 for ln in _read_lines(path) if ln.startswith("## "))


def _bootstrap_writer(gzx_dir):
    os.makedirs(gzx_dir, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(gzx_dir, 0o700)
        except OSError:
            pass
    copied = []
    for name in ("gzx-append.sh", "gzx_lock_append.py"):
        src = os.path.join(SKILL_DIR, name)
        dst = os.path.join(gzx_dir, name)
        if os.path.exists(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)
            copied.append(name)
        if name == "gzx-append.sh" and os.path.exists(dst) and os.name != "nt":
            try:
                mode = os.stat(dst).st_mode
                if not (mode & stat.S_IXUSR):
                    os.chmod(dst, mode | stat.S_IXUSR | stat.S_IRUSR | stat.S_IWUSR)
            except OSError:
                pass
    return copied


def _parse_md_heading_parts(line):
    """「## 概念 · 分层 · 日期」→ [概念, 分层, 日期]（各自 strip）；非格标题 → None。"""
    if not line.startswith("## "):
        return None
    parts = [p.strip() for p in line[3:].strip().split("·")]
    return parts if parts and parts[0] else None


def _parse_md_heading_concept(line):
    parts = _parse_md_heading_parts(line)
    return parts[0] if parts else None


# ---------------------------------------------------------------------------
# issue #10 B 阶段（board #136 v3 定稿，唯一实现依据）：md 侧扫描器与 legacy 契约
# ---------------------------------------------------------------------------

_MD_NARRATIVE_FIELDS = ("证据", "先猜", "顶点原理", "验证题", "用户更懂")

# md 侧扫描器别名表（v3 §4）：归一顺序＝先剥标签尾部括号说明、再接受全角/半角冒号。
# 「依据/原理」是旧别名；「靶」是旧暂停格标签（→关联靶）。别名表只服务判断面与
# 冲突面，不改任何文件；未入表的标签一律落「未映射行」进冲突报告（D-5：不猜）。
_MD_LABEL_ALIASES = {
    "证据": "证据",
    "依据": "证据",
    "先猜": "先猜",
    "顶点原理": "顶点原理",
    "原理": "顶点原理",
    "验证题": "验证题",
    "底部验证题": "验证题",
    "用户更懂": "用户更懂",
    "状态": "状态",
    "来源": "来源",
    "备注": "备注",
    "关联靶": "关联靶",
    "靶": "关联靶",
    "关联节点": "关联节点",
}


def _split_md_label(ln):
    """「- 标签：值」→ (归一标签, 值)；非标签行/别名表外标签 → None。
    归一＝先剥标签尾部括号说明（如「证据(脱敏)」→「证据」），再接受全角/半角
    冒号（用户 B 规范①②：只用于判断，不改文件）。"""
    if not ln.startswith("- "):
        return None
    m = re.match(r"^- (.*?)[：:](.*)$", ln)
    if not m:
        return None
    label = m.group(1).strip()
    label = re.sub(r"[（(][^）)]*[）)]$", "", label).strip()
    canon = _MD_LABEL_ALIASES.get(label)
    if canon is None:
        return None
    return canon, m.group(2).strip()


def _strip_status_note(val):
    """状态值同一行补充说明拆出（用户 B 规范③）：只用于判断，不改文件。"""
    return re.sub(r"\s*[（(][^）)]*[）)]$", "", str(val)).strip()


def _is_paused_row(tier, row):
    """⏸ 判定：与配对循环 :205 同一句口径（分层为 ⏸ 或状态为 ⏸外部前置）。"""
    return tier == "⏸" or row.get("状态") == "⏸外部前置"


def _is_legacy_row(row):
    """legacy 谓词（v3 §3，只按证据不按版本）：该键最新行缺任一叙述字段
    （证据/先猜/顶点原理）且非 ⏸；⏸ 永不进 legacy_cells。"""
    if _is_paused_row(row.get("分层"), row):
        return False
    return any(not row.get(f) for f in ("证据", "先猜", "顶点原理"))


def _extract_md_section(md_path, concept, tier=None):
    """提取概念对应的 map.md 段落（tier 给出时按 (概念,分层) 双键精确命中）。
    按概念名称精确匹配（防止短名如 'Foo' 误抢 'Foo Bar'），
    并倒序查找最后一次出现的段落（与 jsonl 侧取最新行对齐）。"""
    lines = _read_lines(md_path)
    sections = []
    curr = None
    for ln in lines:
        if ln.startswith("## "):
            if curr is not None:
                sections.append(curr)
            curr = [ln]
        elif curr is not None:
            curr.append(ln)
    if curr is not None:
        sections.append(curr)

    for sec in reversed(sections):
        if not sec:
            continue
        parts = _parse_md_heading_parts(sec[0])
        if not parts or parts[0] != concept:
            continue
        if tier is not None and (len(parts) < 2 or parts[1] != tier):
            continue
        return "\n".join(sec).strip()
    return None


def _divergence_cell_check(map_rows, md_sections):
    """重建 + diff（dsh #3055 §5-2）：jsonl 行与 md 格都是 append-only 日志，
    同键 (概念,分层) 按追加顺序**按位配对**（第 k 行配第 k 格——同键多行时
    倒序取最后会把旧行配到新格，实测误报；本注释即 2026-11-28 夹具实证）。
    逐字段比对渲染面：正常格渲染 证据/先猜/顶点原理/底部验证题/用户更懂/状态；
    ⏸ 暂停格渲染 来源/关联靶/关联节点/备注/状态——jsonl 有而渲染面没有的
    字段（如正常格的备注）不比对，不做无据断言。mismatches 上限 10 条。

    issue #10 B 阶段契约（board #136 v3 定稿，唯一实现依据）：
    - legacy 按该键**最新行**判定（缺任一叙述字段 证据/先猜/顶点原理 且非 ⏸，
      复用同一句 is_paused 口径）；⏸ 永不进 legacy_cells；legacy 键仍配对待计
      checked/paired，只跳字段 diff（契约否定句：不得在计数前对 legacy 行
      continue——dsh #3394-2，加跳过分支会打红孤儿公式）；
    - 有限规范化只对新格式格判断面生效（用户 PR #11 B 规范②③）：全角/半角
      冒号同标签、标签括号说明剥除、状态值同行补充说明拆出；
    - 改名候选＝未获认领 jsonl 行池 × 未被认领 md 格池按可复现规则 1:1 贪心
      （同分层不同概念 ∨ 同概念不同分层；按键字典序；上限 min(两池)；判定
      细则不得把 §1 WSL 形状判成 0 条候选——算例 3 条，grok #3425）。候选单独
      返回（rename_candidates），不进 mismatches、不受 10 条封顶；orphan 按
      候选数扣减成对残件；count_diverged 保持真实计数差（raw 行豁免不作用，
      dsh #3420 §二/#3424 §二）。

    返回 dict：checked / mismatches / truncated / orphan_md_before / orphan_md
    （扣候选后）/ rename_candidates / legacy_keys / legacy_cells / legacy_tiers /
    legacy_latest（键→最新行） / paired_sections（键→参与配对格列表，repair 收割用）。
    """
    checked = 0
    mismatches = []
    paired = 0
    truncated = False        # 明细已到上限（Bugbot 4727029068：旧码在此处提前返回，
                             # 把「已配对数」当成第三个返回值即孤立格数写进报告）

    rows_by = {}
    key_order = []
    for row in map_rows:
        k = (row.get("概念"), row.get("分层"))
        if not k[0] or not k[1]:
            continue
        if k not in rows_by:
            key_order.append(k)
        rows_by.setdefault(k, []).append(row)

    secs_by = {}
    for sec in md_sections:
        parts = _parse_md_heading_parts(sec[0]) if sec else None
        if not parts or len(parts) < 2:
            continue          # 无分层的老标题不参与配对（计入 orphan）
        k = (parts[0], parts[1])
        secs_by.setdefault(k, []).append(sec)

    # 改名候选（先于配对循环计算）：未获认领 jsonl 行池 × 未被认领 md 格池，
    # 按可复现规则 1:1 贪心（同分层不同概念 ∨ 同概念不同分层；按键字典序；
    # 上限 min(两池)；细则不得把 §1 WSL 形状判成 0 条候选——算例 3 条，grok #3425）。
    # 候选单独返回，不进 mismatches、不受 10 条封顶（v2.2 补丁 1）。
    left_rows = []
    for k in key_order:
        rs = rows_by.get(k, [])
        ss = secs_by.get(k, [])
        for r in rs[len(ss):]:
            left_rows.append((k, r))
    left_secs = []
    for k in secs_by:
        ss = secs_by[k]
        rs = rows_by.get(k, [])
        for s in ss[len(rs):]:
            left_secs.append((k, s))
    rename_candidates = []
    used_secs = set()
    cand_rows_by_key = {}
    cap = min(len(left_rows), len(left_secs))
    for i in sorted(range(len(left_rows)), key=lambda t: left_rows[t][0]):
        if len(rename_candidates) >= cap:
            break
        k1 = left_rows[i][0]
        for j in sorted(range(len(left_secs)), key=lambda t: left_secs[t][0]):
            if j in used_secs:
                continue
            k2 = left_secs[j][0]
            if k1[1] == k2[1] and k1[0] != k2[0]:
                rule = "同分层不同概念"
            elif k1[0] == k2[0] and k1[1] != k2[1]:
                rule = "同概念不同分层"
            else:
                continue
            rename_candidates.append({
                "jsonl键": {"概念": k1[0], "分层": k1[1]},
                "md标题键": {"概念": k2[0], "分层": k2[1]},
                "规则": rule,
            })
            used_secs.add(j)
            cand_rows_by_key[k1] = cand_rows_by_key.get(k1, 0) + 1
            break

    label_normal = [("证据", "证据"), ("先猜", "先猜"), ("顶点原理", "顶点原理"),
                    ("验证题", "底部验证题"), ("用户更懂", "用户更懂"),
                    ("状态", "状态")]
    label_paused = [("来源", "来源"), ("关联靶", "关联靶"),
                    ("关联节点", "关联节点"), ("备注", "备注"),
                    ("状态", "状态")]
    legacy_keys = []
    legacy_latest = {}
    legacy_tiers = {}
    paired_sections = {}
    for k in key_order:
        rs = rows_by.get(k, [])
        ss = secs_by.get(k, [])
        latest = rs[-1] if rs else None
        is_legacy = latest is not None and _is_legacy_row(latest)
        if is_legacy:
            legacy_keys.append(k)
            legacy_latest[k] = latest
        surplus = len(rs) - len(ss)
        # 「md 缺格」条目：改名候选**完全解释**的键（该键剩余行全部被候选认领）
        # 不写「md 缺格」——改名单独报（用户 B 规范③「不要写 md 缺格」）；部分
        # 解释（如 ⑭a 两行一候选）仍保留条目，残余/26 由真实计数差兜底。
        rename_fully_explains = (surplus > 0
                                 and cand_rows_by_key.get(k, 0) == surplus)
        if surplus > 0 and not rename_fully_explains:
            if len(mismatches) >= 10:
                truncated = True
            else:
                mismatches.append({"格": k[0], "分层": k[1],
                                   "问题": "md 缺 %d 个对应格" % surplus})
        paired_sections[k] = ss[:len(rs)]
        for idx, row in enumerate(rs):
            if idx >= len(ss):
                break
            sec = ss[idx]
            checked += 1
            paired += 1          # 计数在字段循环之前——legacy 只跳 diff，不得先 continue
            if is_legacy:
                continue
            row_is_paused = _is_paused_row(k[1], row)
            for key, label in (label_paused if row_is_paused else label_normal):
                if key not in row:
                    continue
                expected = str(row[key])
                label_canon = _MD_LABEL_ALIASES.get(label, label)
                actual = None
                for ln in sec:
                    parts = _split_md_label(ln)
                    if parts is not None and parts[0] == label_canon:
                        actual = parts[1]
                        break
                if key == "状态" and actual is not None:
                    hit = _strip_status_note(actual) == _strip_status_note(expected)
                else:
                    hit = actual == expected
                if not hit:
                    if len(mismatches) >= 10:
                        truncated = True      # 明细封顶：只停止记录，配对继续——孤立格数才算得准
                    else:
                        mismatches.append({"格": k[0], "分层": k[1], "字段": label,
                                           "jsonl": expected, "md": actual})
    orphan_md_before = max(0, len(md_sections) - paired)
    orphan_md = max(0, orphan_md_before - len(rename_candidates))
    legacy_cells = 0
    for k in legacy_keys:
        n = min(len(rows_by.get(k, [])), len(secs_by.get(k, [])))
        legacy_cells += n
        legacy_tiers[k[1]] = legacy_tiers.get(k[1], 0) + n
    return {
        "checked": checked,
        "mismatches": mismatches,
        "truncated": truncated,
        "orphan_md_before": orphan_md_before,
        "orphan_md": orphan_md,
        "rename_candidates": rename_candidates,
        "legacy_keys": legacy_keys,
        "legacy_cells": legacy_cells,
        "legacy_tiers": legacy_tiers,
        "legacy_latest": legacy_latest,
        "paired_sections": paired_sections,
    }


def _divergence_report(gzx_dir):
    md_path = os.path.join(gzx_dir, "map.md")
    jsonl_path = os.path.join(gzx_dir, "map.jsonl")
    md_count = _count_md_cells(md_path)
    map_rows, bad_lines, jsonl_total = _parse_jsonl(jsonl_path)

    # 重建 + diff：把 md 切成格，jsonl 每行按 (概念,分层) 配对逐字段比对
    sections = []
    curr = None
    for ln in _read_lines(md_path):
        if ln.startswith("## "):
            if curr is not None:
                sections.append(curr)
            curr = [ln]
        elif curr is not None:
            curr.append(ln)
    if curr is not None:
        sections.append(curr)

    cc = _divergence_cell_check(map_rows, sections)
    count_diverged = md_count != jsonl_total
    # v3 §4 单一算术（dsh #3420 §二 定稿四行，#3428 逐行确认）：
    #   raw       = count_diverged ∨ orphan_md>0 ∨ mismatches 非空 （豁免不作用于本行）
    #   残余       = 0 if (jsonl_total==0 ∧ md_count>0) else raw    （legacy-md-only 整支豁免：
    #               计数与 orphan 同时归零——只归零计数会让 orphan 顶出来 ⇒26）
    #   diverged  = raw ∨ rename_candidates 非空                    （改名未裁决仍 true）
    #   rc(repair)= 26 if 残余≠0 else (24 if diverged else 0)        （check-divergence 仍 0/24）
    raw = count_diverged or cc["orphan_md"] > 0 or bool(cc["mismatches"])
    legacy_md_only = jsonl_total == 0 and md_count > 0
    residual = 0 if legacy_md_only else (1 if raw else 0)
    diverged = raw or bool(cc["rename_candidates"])
    rep = {
        "diverged": diverged,
        "residual": bool(residual),
        "md_count": md_count,
        "jsonl_count": jsonl_total,
        "jsonl_bad_lines": bad_lines,
        "cell_check": {
            "checked": cc["checked"],
            "mismatches": cc["mismatches"],
            "mismatches_truncated": cc["truncated"],
            "orphan_md_cells": cc["orphan_md"],
            "orphan_md_before_candidates": cc["orphan_md_before"],
            "legacy_cells": cc["legacy_cells"],
            "legacy_tiers": cc["legacy_tiers"],
            "legacy_keys": [list(k) for k in cc["legacy_keys"]],
            "rename_candidates": cc["rename_candidates"],
        },
    }
    # reason 计算移出 diverged 门（#3409-①）：diverged==False 也要能产 reason。
    # 优先序 legacy-md-only > rename-pending > legacy-present > count/field-mismatch
    # （rename-pending/legacy-present 仅残余==0 可命中；count/field-mismatch 仅
    #  残余≠0 可命中；干净账本缺省不出键——dsh #3424 §三，grok #3425 确认）。
    reason = None
    hint = None
    if legacy_md_only:
        reason = "legacy-md-only"
        hint = "检测到遗留 md-only 格（map.jsonl 为空）；无需迁移，新格将同时写入两侧"
    elif residual == 0 and cc["rename_candidates"]:
        reason = "rename-pending"
        hint = "疑似改名候选已列出（cell_check.rename_candidates）；人工定夺后才可能收敛，repair 不自动改名"
    elif residual == 0 and not diverged and cc["legacy_cells"]:
        reason = "legacy-present"
        hint = ("旧格式格 %d 个（cell_check.legacy_cells）；信息性报告——迁移用 "
                "gzx_cli.py repair（先备份、只追加、不重写）" % cc["legacy_cells"])
    elif residual != 0:
        if cc["mismatches"] and not count_diverged:
            reason = "field-mismatch"
            hint = ("格数一致但字段比对不符（cell_check.mismatches）；不得就地改写 map.md——"
                    "旧格式格用 repair 迁移，其余经 save-cell 以新行追加对齐")
        elif cc["legacy_cells"] or cc["rename_candidates"] or cc["orphan_md"] > 0:
            reason = "count-mismatch"
            hint = ("map.md(%d 格) 与 map.jsonl(%d 行) 不一致；存在旧格式格/未配对格/疑似改名，"
                    "不可据 map.jsonl 无损重建——用 repair 查看迁移计划或人工处理"
                    % (md_count, jsonl_total))
        else:
            reason = "count-mismatch"
            hint = ("map.md(%d 格) 与 map.jsonl(%d 行) 不一致；map.jsonl 各行均为全字段行，"
                    "可据其无损重建 map.md" % (md_count, jsonl_total))
    if reason is not None:
        rep["reason"] = reason
        rep["hint"] = hint
    return rep


def _selftest_writer(gzx_dir):
    """真实直执行写入器自检（badtarget 应回退出码 21 且带 unknown target）。"""
    writer_sh = os.path.join(gzx_dir, "gzx-append.sh")
    if not os.path.exists(writer_sh):
        return False, "writer not found"
    try:
        if os.name == "nt":
            # 共享探测（gzx_lock_append.find_git_bash）：先固定安装位，which 结果
            # 须为 MINGW/MSYS——which("bash") 裸用可能选中 WSL bash（grok #3054 A-7）
            bash_bin = find_git_bash()
            if bash_bin is None:
                return False, "no usable bash (MINGW/MSYS) on Windows"
            cmd = [bash_bin, writer_sh, "badtarget"]
        else:
            cmd = [writer_sh, "badtarget"]
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        ok = r.returncode == 21 and b"unknown target" in r.stderr
        return ok, r.stderr.decode("utf-8", "replace").strip()
    except Exception as e:
        return False, str(e)


def cmd_preflight(gzx_dir):
    copied = _bootstrap_writer(gzx_dir)
    writer_ok, writer_diag = _selftest_writer(gzx_dir)
    pend_lines = [ln for ln in _read_lines(os.path.join(gzx_dir, "pending.md")) if ln.strip()]
    cand_rows, cand_bad, _ = _parse_jsonl(os.path.join(gzx_dir, "candidates.jsonl"))
    map_rows, map_bad, _ = _parse_jsonl(os.path.join(gzx_dir, "map.jsonl"))

    latest_by_concept = {}
    paused_by_target = {}
    for idx, row in enumerate(map_rows):
        concept = row.get("概念")
        if not concept:
            continue
        is_paused = row.get("分层") == "⏸" or row.get("状态") == "⏸外部前置"
        if is_paused:
            tid = row.get("关联靶") or ""
            paused_by_target.setdefault(tid, []).append({
                "概念": concept,
                "关联节点": row.get("关联节点", ""),
                "首次": row.get("首次", ""),
                "备注": row.get("备注", ""),
            })
        else:
            latest_by_concept[concept] = {
                "seq": idx + 1,
                "概念": concept,
                "分层": row.get("分层", ""),
                "状态": row.get("状态", ""),
                "上次复验": row.get("上次复验") or row.get("首次", ""),
                "有验证题": bool(row.get("验证题")),
            }

    div = _divergence_report(gzx_dir)
    legacy_md = None
    if div.get("reason") == "legacy-md-only":
        legacy_md = "\n".join(_read_lines(os.path.join(gzx_dir, "map.md")))

    out = {
        "gzx_dir": gzx_dir,
        "bootstrapped": copied,
        "writer_ready": writer_ok,
        "writer_selftest": {"ok": writer_ok, "diag": writer_diag},
        "pending": {"count": len(pend_lines), "lines": pend_lines},
        "candidates": {
            "count": len(cand_rows),
            "bad_lines": cand_bad,
            "recent": cand_rows[-10:],
        },
        "map": {
            "total_rows": len(map_rows),
            "bad_lines": map_bad,
            "unique_concepts": len(latest_by_concept),
            "concepts": list(latest_by_concept.values()),
            "paused_by_target": paused_by_target,
        },
        "divergence": div,
    }
    if legacy_md is not None:
        out["legacy_md"] = legacy_md
    print(json.dumps(out, ensure_ascii=False, indent=2))
    # issue #10：发散时 preflight 与 check-divergence 同契约返回 24（mechanism.md §1
    # 本就承诺两命令都报 24；旧码固定 return 0，只看退出码的调用方会在发散时漏报）。
    # 退出码只表达发散与否；writer_ready 等运行健康度仍走 JSON 字段，不改契约。
    return 24 if div.get("diverged") else 0


def cmd_cell(gzx_dir, concept, tier=None):
    """读格。同一概念在 map.md/jsonl 里跨多个分层时（dsh #3055 §5-1 的跨层
    last-wins 取错格问题）不静默返回，报歧义（退出码 25）并附分层候选；
    需要精确取格用 cell <概念> <分层>。"""
    map_rows, _, _ = _parse_jsonl(os.path.join(gzx_dir, "map.jsonl"))
    rows = [r for r in map_rows if r.get("概念") == concept]
    if tier is not None:
        latest = None
        for r in rows:
            if r.get("分层") == tier:
                latest = r
        md_sec = _extract_md_section(os.path.join(gzx_dir, "map.md"), concept, tier)
        print(json.dumps({
            "概念": concept,
            "分层": tier,
            "jsonl_latest": latest,
            "md_section": md_sec,
        }, ensure_ascii=False, indent=2))
        return 0

    tiers = []
    for r in rows:
        t = r.get("分层", "")
        if t not in tiers:
            tiers.append(t)
    if len(tiers) > 1:
        print(json.dumps({
            "概念": concept,
            "ambiguous": True,
            "分层候选": tiers,
            "jsonl_latest": None,
            "md_section": None,
            "hint": "同一概念存在多个分层；用 cell <概念> <分层> 精确取格",
        }, ensure_ascii=False, indent=2))
        return 25
    latest = rows[-1] if rows else None
    md_sec = _extract_md_section(os.path.join(gzx_dir, "map.md"), concept)
    print(json.dumps({
        "概念": concept,
        "jsonl_latest": latest,
        "md_section": md_sec,
    }, ensure_ascii=False, indent=2))
    return 0


def _validate_and_render_cell(obj):
    if not isinstance(obj, dict):
        return None, None, "payload must be a JSON object"
    concept = _single_line(obj.get("概念"))
    tier = _single_line(obj.get("分层"))
    source = _single_line(obj.get("来源"))
    status = _single_line(obj.get("状态"))
    if not concept or not tier or not source or not status:
        return None, None, "missing required fields: 概念 / 分层 / 来源 / 状态"

    today = _today()
    first = _single_line(obj.get("首次")) or today
    last_re = _single_line(obj.get("上次复验")) or first
    note = _single_line(obj.get("备注"))
    is_paused = (tier == "⏸" or status == "⏸外部前置")

    if is_paused:
        target_id = _single_line(obj.get("关联靶"))
        node_id = _single_line(obj.get("关联节点"))
        if not target_id or not node_id:
            return None, None, "paused cell requires 关联靶 and 关联节点"
        row = {
            "概念": concept,
            "分层": "⏸",
            "来源": source,
            "关联靶": target_id,
            "关联节点": node_id,
            "首次": first,
            "状态": "⏸外部前置",
            "备注": note,
        }
        md_lines = [
            "## %s · ⏸ · %s" % (concept, first),
            "- 来源：%s" % source,
            "- 关联靶：%s" % target_id,
            "- 关联节点：%s" % node_id,
            "- 备注：%s" % (note or "外部前置搭桥放行"),
            "- 状态：⏸外部前置",
            "",
        ]
    else:
        guess = _single_line(obj.get("先猜"))
        q = _single_line(obj.get("验证题"))
        if not guess:
            return None, None, "missing required field: 先猜 (use '%s' if needed)" % ABSTAIN
        if not q:
            return None, None, "missing required field: 验证题 (use '%s' if needed)" % ABSTAIN
        evidence = _single_line(obj.get("证据")) or ABSTAIN
        principle = _single_line(obj.get("顶点原理")) or ABSTAIN
        user_knows = _single_line(obj.get("用户更懂")) or "无"
        row = {
            "概念": concept,
            "分层": tier,
            "来源": source,
            "先猜": guess,
            "证据": evidence,
            "顶点原理": principle,
            "验证题": q,
            "用户更懂": user_knows,
            "首次": first,
            "上次复验": last_re,
            "状态": status,
            "备注": note,
        }
        md_lines = [
            "## %s · %s · %s" % (concept, tier, first),
            "- 证据：%s" % evidence,
            "- 先猜：%s" % guess,
            "- 顶点原理：%s" % principle,
            "- 底部验证题：%s" % q,
            "- 用户更懂：%s" % user_knows,
            "- 状态：%s" % status,
            "",
        ]

    jsonl_line = json.dumps(row, ensure_ascii=False) + "\n"
    md_block = "\n".join(md_lines) + "\n"
    return md_block, jsonl_line, None


def cmd_save_cell(gzx_dir):
    # stdin 按字节读 + 显式 UTF-8 解码：Windows 控制台（cp1252 实测）把文本模式的
    # stdin 也按本地编码解码，中文 JSON 的键会被读成乱码导致「缺字段」——
    # 跨平台口径（PR #7 P1）：JSON 必须是 UTF-8。
    raw_bytes = sys.stdin.buffer.read()
    try:
        raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as e:
        sys.stderr.write("gzx-cli: stdin is not valid UTF-8: %s\n" % e)
        return 21
    if not raw.strip():
        sys.stderr.write("gzx-cli: empty stdin\n")
        return 21
    try:
        obj = json.loads(raw)
    except ValueError as e:
        sys.stderr.write("gzx-cli: invalid JSON: %s\n" % e)
        return 21
    md_block, jsonl_line, err = _validate_and_render_cell(obj)
    if err:
        sys.stderr.write("gzx-cli: %s\n" % err)
        return 21
    rc, msg = lock_append_map_pair(gzx_dir, md_block, jsonl_line)
    sys.stderr.write("gzx-cli: %s\n" % msg)
    if rc == 0:
        print(json.dumps({"ok": True, "message": msg}, ensure_ascii=False))
    return rc


def cmd_pending_add(gzx_dir):
    data = sys.stdin.buffer.read()
    if not data.strip():
        sys.stderr.write("gzx-cli: empty stdin\n")
        return 21
    if not data.endswith(b"\n"):
        data += b"\n"
    rc, msg = lock_append(gzx_dir, "pending", data)
    sys.stderr.write("gzx-cli: %s\n" % msg)
    return rc


def cmd_pending_clear(gzx_dir):
    rc, msg = lock_truncate(gzx_dir, "pending")
    sys.stderr.write("gzx-cli: %s\n" % msg)
    return rc


# ---------------------------------------------------------------------------
# issue #10 B 阶段：repair（board #136 v3 §5 定稿；两边成对追加、零重写）
# ---------------------------------------------------------------------------

def _harvest_section_narrative(sec):
    """md 侧扫描器（v3 §4）：格内标签行 → 别名表归一 → 叙述字段收割。
    未映射行（别名表外标签、无标签叙述）与备注/关联靶类带值行分开收集，
    供冲突报告（D-5：无法确定归属的不动、不猜）。只读，不改文件。
    返回 (叙述字段dict, 未映射行list, 非收割带值行list)。"""
    got = {}
    unmapped = []
    carried = []
    for ln in sec:
        if not ln.startswith("- "):
            continue
        parts = _split_md_label(ln)
        if parts is None:
            unmapped.append(ln)
            continue
        canon, val = parts
        if canon in _MD_NARRATIVE_FIELDS:
            got.setdefault(canon, val)
        elif canon in ("备注", "关联靶"):
            carried.append(ln)
        # 状态/来源/关联节点 由最新行自带，不收割、不记冲突
    return got, unmapped, carried


def _render_full_row(row):
    """按 save-cell 同一渲染面把全字段行渲染成 md 格。缺字段的键在 repair 里
    走冲突（D-6），不经此函数——本函数不做任何 ABSTAIN 合成（v3 §5⑤）。"""
    first = _single_line(row.get("首次")) or _today()
    md_lines = [
        "## %s · %s · %s" % (row["概念"], row["分层"], first),
        "- 证据：%s" % row.get("证据", ""),
        "- 先猜：%s" % row.get("先猜", ""),
        "- 顶点原理：%s" % row.get("顶点原理", ""),
        "- 底部验证题：%s" % row.get("验证题", ""),
        "- 用户更懂：%s" % row.get("用户更懂", "无"),
        "- 状态：%s" % row.get("状态", ""),
        "",
    ]
    jsonl_line = json.dumps(row, ensure_ascii=False) + "\n"
    md_block = "\n".join(md_lines) + "\n"
    return md_block, jsonl_line


def _plan_repair_items(gzx_dir, rep):
    """v3 §5③ 计划：每个待迁移键＝该键**最新行**（legacy、非改名候选、有参与
    配对格）＋md 侧扫描器收获叙述 → 合成全字段行 → save-cell 同型成对追加。
    收割后仍缺 证据/先猜/顶点原理/验证题 的键不迁移、列冲突（D-6 默认保留旧
    格式；人工确认后经 save-cell 以 ABSTAIN 常量显式填再迁移）。用户更懂缺省
    「无」（save-cell 同款默认，非弃权声明）。返回 (items, conflicts)。"""
    md_path = os.path.join(gzx_dir, "map.md")
    jsonl_path = os.path.join(gzx_dir, "map.jsonl")
    map_rows, _, _ = _parse_jsonl(jsonl_path)
    rows_by = {}
    for row in map_rows:
        k = (row.get("概念"), row.get("分层"))
        if not k[0] or not k[1]:
            continue
        rows_by.setdefault(k, []).append(row)
    sections = []
    curr = None
    for ln in _read_lines(md_path):
        if ln.startswith("## "):
            if curr is not None:
                sections.append(curr)
            curr = [ln]
        elif curr is not None:
            curr.append(ln)
    if curr is not None:
        sections.append(curr)
    secs_by = {}
    for sec in sections:
        parts = _parse_md_heading_parts(sec[0]) if sec else None
        if not parts or len(parts) < 2:
            continue
        secs_by.setdefault((parts[0], parts[1]), []).append(sec)

    rename_jsonl_keys = set()
    for c in rep["cell_check"]["rename_candidates"]:
        jk = c["jsonl键"]
        rename_jsonl_keys.add((jk["概念"], jk["分层"]))

    items = []
    conflicts = []
    for kk in rep["cell_check"]["legacy_keys"]:
        k = (kk[0], kk[1])
        if k in rename_jsonl_keys:
            continue            # v3 §5⑥：未裁决改名键不动
        rs = rows_by.get(k, [])
        ss = secs_by.get(k, [])
        n = min(len(rs), len(ss))
        if n <= 0:
            continue            # 无参与配对格：归残余/候选面，不在迁移计划内
        latest = dict(rs[-1])
        harvest = {}
        unmapped = []
        carried = []
        for sec in ss[:n]:
            h, u, e = _harvest_section_narrative(sec)
            for f, v in h.items():
                harvest.setdefault(f, v)
            unmapped.extend(u)
            carried.extend(e)
        missing = [f for f in ("证据", "先猜", "顶点原理", "验证题")
                   if not harvest.get(f) and not latest.get(f)]
        if missing:
            conflicts.append({"键": k[0], "分层": k[1], "缺字段": missing,
                              "未映射行": unmapped, "带值未收割行": carried,
                              "处置": "默认保留旧格式；人工确认后经 save-cell 以 ABSTAIN 显式填再迁移"})
            continue
        for f in _MD_NARRATIVE_FIELDS:
            if not latest.get(f):
                latest[f] = harvest.get(f, "无" if f == "用户更懂" else "")
        md_block, jsonl_line = _render_full_row(latest)
        items.append({"键": k[0], "分层": k[1],
                      "jsonl_bytes": len(jsonl_line.encode("utf-8")),
                      "md_bytes": len(md_block.encode("utf-8")),
                      "row": latest, "md_block": md_block, "jsonl_line": jsonl_line})
    items.sort(key=lambda it: (it["键"], it["分层"]))
    conflicts.sort(key=lambda c: (c["键"], c["分层"]))
    return items, conflicts


def _backup_both(gzx_dir):
    """D-4：备份 map.md/map.jsonl 到数据目录 backups/（0700），UTC 时间戳命名，
    同秒冲突加 _1/_2；两文件都成功才继续，任一失败删除已建份并报错
    （备份发生在任何写入之前，原文件本就未动）。返回 (路径list, 错误str)。"""
    backups_dir = os.path.join(gzx_dir, "backups")
    os.makedirs(backups_dir, exist_ok=True)
    try:
        os.chmod(backups_dir, 0o700)
    except OSError:
        pass
    ts = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    made = []
    for name in ("map.md", "map.jsonl"):
        base = os.path.join(backups_dir, "%s.%sZ.bak" % (name, ts))
        path = None
        for suffix in ("", "_1", "_2"):
            cand = base + suffix
            if not os.path.exists(cand):
                path = cand
                break
        if path is None:
            for p in made:
                try:
                    os.remove(p)
                except OSError:
                    pass
            return None, "backup name collision for %s (same-second _1/_2 taken)" % name
        try:
            shutil.copy2(os.path.join(gzx_dir, name), path)
        except OSError as e:
            for p in made:
                try:
                    os.remove(p)
                except OSError:
                    pass
            return None, "backup failed for %s: %s" % (name, e)
        made.append(path)
    return made, None


def cmd_repair(gzx_dir, apply=False):
    """issue #10 B 阶段 repair（board #136 v3 §5 定稿）。dry-run 只打印计划
    （行数/字节数/键/冲突清单），不建备份不写盘；--apply 先备份→每键成对追加
    （save-cell 同型 lock_append_map_pair：jsonl +1 行、md +1 格，旧格原样保留）
    →收尾无条件复算发散。不重写任何已有内容；不合成 ABSTAIN；不清除疑似改名；
    rc 由 (残余, diverged) 公式定：0 成功/零改动、21 用法/IO/备份失败（原语 23
    映射 21）、24 发散待人工定夺（改名未裁决/legacy-md-only 预期真值）、26 有
    冲突或异常态。计划为空 ∧ 残余≠0 ⇒ 异常态（半写嫌疑）exit 26 拒绝盲修；
    人工恢复＝本轮 backups/ 两份副本盖回 → check-divergence 回 0 → 再跑 repair。"""
    rep = _divergence_report(gzx_dir)
    residual = bool(rep.get("residual"))
    diverged = bool(rep.get("diverged"))
    items, conflicts = _plan_repair_items(gzx_dir, rep)

    def _rc_from(rep_now):
        return 26 if rep_now.get("residual") else (24 if rep_now.get("diverged") else 0)

    if not apply:
        out = {
            "mode": "dry-run",
            "residual": residual,
            "diverged": diverged,
            "would_apply": bool(items),
            "plan": [{k: it[k] for k in ("键", "分层", "jsonl_bytes", "md_bytes")}
                     for it in items],
            "conflicts": conflicts,
            "rename_candidates": rep["cell_check"]["rename_candidates"],
            "legacy_cells": rep["cell_check"]["legacy_cells"],
            "rc_if_applied_formula": _rc_from(rep),
            "hint": "dry-run 只读：未建备份、未写盘；--apply 才落盘（先备份）",
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 26 if residual else (24 if diverged else 0)

    if not items:
        if residual:
            out = {
                "mode": "apply",
                "ok": False,
                "abnormal": True,
                "reason": rep.get("reason"),
                "hint": rep.get("hint"),
                "plan": [],
                "residual": residual,
                "final": {"diverged": diverged, "residual": residual,
                          "reason": rep.get("reason"), "hint": rep.get("hint"),
                          "md_count": rep.get("md_count"),
                          "jsonl_count": rep.get("jsonl_count"),
                          "legacy_cells": rep["cell_check"]["legacy_cells"],
                          "rename_candidates": rep["cell_check"]["rename_candidates"]},
                "diagnosis": ("计划为空却有残余——异常态（含半写嫌疑：jsonl+1/md+0 或 "
                              "md 尾部无换行残行）；拒绝盲修"),
                "recovery": ("人工恢复＝用数据目录 backups/ 里最近两份副本盖回 map.md 与 "
                             "map.jsonl，check-divergence 回 0 后再跑 repair"),
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 26
        out = {
            "mode": "apply",
            "ok": True,
            "applied": [],
            "appended": 0,
            "backups": None,
            "conflicts": conflicts,
            "final": {"diverged": diverged, "residual": residual,
                      "reason": rep.get("reason"), "hint": rep.get("hint"),
                      "legacy_cells": rep["cell_check"]["legacy_cells"],
                      "rename_candidates": rep["cell_check"]["rename_candidates"]},
            "message": "计划为空：零写入、零备份（rc 仍按公式）",
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return _rc_from(rep)

    backups, err = _backup_both(gzx_dir)
    if err:
        sys.stderr.write("gzx-cli: %s\n" % err)
        return 21
    applied = []
    for it in items:
        rc, msg = lock_append_map_pair(gzx_dir, it["md_block"], it["jsonl_line"])
        if rc != 0:
            sys.stderr.write("gzx-cli: repair append failed for %s|%s (rc=%d): %s\n"
                             % (it["键"], it["分层"], rc, msg))
            out = {
                "mode": "apply",
                "ok": False,
                "failed_key": {"键": it["键"], "分层": it["分层"]},
                "applied_before_failure": applied,
                "backups": backups,
                "recovery": ("写入失败（原语 rc=%d 映射 21）：人工恢复＝用本轮 backups/ "
                             "两份副本盖回两个文件，check-divergence 回 0 后再跑 repair" % rc),
            }
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 21
        applied.append({"键": it["键"], "分层": it["分层"]})

    rep2 = _divergence_report(gzx_dir)     # 无条件复算（不看计划是否为空）
    out = {
        "mode": "apply",
        "ok": True,
        "applied": applied,
        "appended": len(applied) * 2,
        "backups": backups,
        "conflicts": conflicts,
        "final": {
            "diverged": rep2.get("diverged"),
            "residual": rep2.get("residual"),
            "reason": rep2.get("reason"),
            "hint": rep2.get("hint"),
            "md_count": rep2.get("md_count"),
            "jsonl_count": rep2.get("jsonl_count"),
            "legacy_cells": rep2["cell_check"]["legacy_cells"],
            "rename_candidates": rep2["cell_check"]["rename_candidates"],
            "mismatches": rep2["cell_check"]["mismatches"],
            "orphan_md_cells": rep2["cell_check"]["orphan_md_cells"],
        },
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return _rc_from(rep2)


def cmd_check_divergence(gzx_dir):
    rep = _divergence_report(gzx_dir)
    print(json.dumps(rep, ensure_ascii=False))
    if rep["diverged"]:
        sys.stderr.write(
            "gzx-cli: divergence detected: md_count=%d jsonl_count=%d — %s\n"
            % (rep["md_count"], rep["jsonl_count"], rep.get("hint", ""))
        )
        return 24
    return 0


def main(argv=None):
    # 输出流强制 UTF-8：preflight/cell 打印中文 JSON，Windows cp1252 控制台打印即崩
    # （与 hooks/test-gzx-*.py 的同款防护一致）。
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = sys.argv[1:] if argv is None else argv
    if not args:
        sys.stderr.write(
            "usage: gzx_cli.py <preflight|cell <concept>|save-cell|pending-add|pending-clear|"
            "check-divergence|repair [--dry-run|--apply]>\n"
        )
        return 21
    gzx_dir = _gzx_dir()
    sub = args[0]
    if sub == "preflight":
        return cmd_preflight(gzx_dir)
    if sub == "cell":
        if len(args) < 2:
            sys.stderr.write("usage: gzx_cli.py cell <概念> [分层]\n")
            return 21
        tier = args[2] if len(args) > 2 else None
        return cmd_cell(gzx_dir, " ".join(args[1:2]), tier)
    if sub == "save-cell":
        return cmd_save_cell(gzx_dir)
    if sub == "pending-add":
        return cmd_pending_add(gzx_dir)
    if sub == "pending-clear":
        return cmd_pending_clear(gzx_dir)
    if sub == "check-divergence":
        return cmd_check_divergence(gzx_dir)
    if sub == "repair":
        # v3 §5：repair 不接受任何路径参数（目标只从 GZX_DIR 派生——官方件
        # 自校验信任面压到最小）。可接受三种形态：不带参数（=dry-run）、--dry-run
        # （显式只看计划，用户 B 规范原措辞）、--apply（落盘）。
        extra = args[1:]
        if extra not in ([], ["--dry-run"], ["--apply"]):
            sys.stderr.write(
                "gzx-cli: repair 只接受可选的 --apply（落盘）或 --dry-run（只看计划）；不接受任何路径参数\n")
            return 21
        return cmd_repair(gzx_dir, apply=(extra == ["--apply"]))
    sys.stderr.write("gzx-cli: unknown subcommand: %s\n" % sub)
    return 21


if __name__ == "__main__":
    raise SystemExit(main())
