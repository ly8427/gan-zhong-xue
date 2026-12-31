#!/usr/bin/env bash
# 零依赖手工校验脚本，仅供手动运行，不接入 CI。
# 检查四方版本、自检条数、铁律 1–11，以及核心红线标记。
#
# 用法（任意目录均可）：
#   ./tests/check-invariants.sh
#   bash /path/to/tests/check-invariants.sh

set -u
export LC_ALL=C

SCRIPT_DIR=$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
REPO_ROOT=$(cd -P -- "$SCRIPT_DIR/.." && pwd -P) || exit 1

SKILL=skills/gan-zhong-xue/SKILL.md
PLUGIN=.claude-plugin/plugin.json
MARKET=.claude-plugin/marketplace.json
CHANGELOG=CHANGELOG.md
FAILED=0

pass() { printf 'PASS: %s\n' "$1"; }
fail() {
  printf 'FAIL: %s\n' "$1"
  [ "$#" -lt 2 ] || printf '%s\n' "$2" | sed 's/^/  /'
  FAILED=1
}

section() {
  [ -r "$REPO_ROOT/$SKILL" ] || return 0
  TITLE="$1" awk '
    {
      sub(/\r$/, "")
      line = $0
      sub(/^[ \t]+/, "", line)
      mark = substr(line, 1, 3)
      if (!fence && (mark == sprintf("%c%c%c", 96,96,96) || mark == "~~~")) {
        fence = mark
        if (inside) print
        next
      }
      if (fence) {
        if (mark == fence) fence = ""
        if (inside) print
        next
      }
      if ($0 ~ /^#+[ \t]/) {
        level = 0
        while (substr($0, level+1, 1) == "#") level++
        title = substr($0, level+1)
        sub(/^[ \t]+/, "", title)
        if (inside && level <= startlevel) { inside = 0; exit }
        if (!inside && index(title, ENVIRON["TITLE"]) == 1) {
          inside = 1
          startlevel = level
        }
      }
      if (inside) print
    }' "$REPO_ROOT/$SKILL"
}

# 只读取插件顶层或 marketplace 的 plugins 条目中的 version。
json_version() {
  [ -r "$REPO_ROOT/$1" ] || return 0
  MODE="$2" awk '
    { doc = doc $0 "\n" }
    END {
      len = length(doc)
      for (i = 1; i <= len; i++) {
        c = substr(doc, i, 1)
        if (c == "\"") {
          value = ""
          for (i++; i <= len; i++) {
            d = substr(doc, i, 1)
            if (d == "\\") { i++; continue }
            if (d == "\"") break
            value = value d
          }
          j = i + 1
          while (j <= len && substr(doc, j, 1) ~ /^[ \t\r\n]$/) j++
          if (depth > 0 && kind[depth] == "{") {
            if (substr(doc, j, 1) == ":") key[depth] = value
            else if (key[depth] == "version") {
              if (ENVIRON["MODE"] == "plugin" && depth == 1) print value
              if (ENVIRON["MODE"] == "market" && depth == 3 &&
                  key[1] == "plugins" && kind[2] == "[") print value
            }
          }
        } else if (c == "{" || c == "[") {
          depth++; kind[depth] = c; key[depth] = ""
        } else if (c == "}" || c == "]") {
          if (depth > 0) depth--
        }
      }
    }' "$REPO_ROOT/$1"
}

skill_version=""
if [ -r "$REPO_ROOT/$SKILL" ]; then
  skill_version=$(awk '
    { sub(/\r$/, "") }
    /^[ \t]*version[ \t]*:/ {
      if (match($0, /[0-9]+\.[0-9]+\.[0-9]+/)) print substr($0, RSTART, RLENGTH)
      exit
    }
    /^#[ \t]/ {
      if (match($0, /v[0-9]+\.[0-9]+\.[0-9]+/)) {
        print substr($0, RSTART+1, RLENGTH-1)
        exit
      }
    }
    /^[>* \t-]*(当前版本|版本)/ {
      if (match($0, /[0-9]+\.[0-9]+\.[0-9]+/)) {
        print substr($0, RSTART, RLENGTH)
        exit
      }
    }' "$REPO_ROOT/$SKILL")
fi

log_version=""
if [ -r "$REPO_ROOT/$CHANGELOG" ]; then
  log_version=$(awk '
    { sub(/\r$/, "") }
    /^##[ \t]+v?[0-9]/ {
      sub(/^##[ \t]+v?/, "")
      if (match($0, /^[0-9]+\.[0-9]+\.[0-9]+/)) {
        rest = substr($0, RLENGTH+1)
        if (rest == "" || rest ~ /^[ \t]/) print substr($0, 1, RLENGTH)
      }
      exit
    }' "$REPO_ROOT/$CHANGELOG")
fi

files=("$SKILL" "$PLUGIN" "$MARKET" "$CHANGELOG")
versions=("$skill_version" "$(json_version "$PLUGIN" plugin)" "$(json_version "$MARKET" market)" "$log_version")
bad=0
diag=""
for i in 0 1 2 3; do
  v=${versions[i]}
  if [[ ! "$v" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    bad=1
    v="缺失或无效"
    [ -r "$REPO_ROOT/${files[i]}" ] || v="文件不存在或不可读"
  fi
  [ "$v" = "${versions[0]}" ] || bad=1
  diag="$diag${files[i]}: $v"$'\n'
done
if [ "$bad" -eq 0 ]; then
  pass "四处版本号一致（${versions[0]}）"
else
  fail "四处版本号缺失或不一致" "${diag%$'\n'}"
fi

checks=$(section "自检")
actual=$(printf '%s\n' "$checks" | awk '/^[ \t]*-[ \t]+\[[ xX]\]/ {n++} END {print n+0}')
limits=$(section "已知")

counts() {
  printf '%s\n' "$1" | awk '
    {
      line = $0
      gsub(/\*\*/, "", line)
      if (match(line, /[0-9]+[ \t]*条[ \t]*自检/)) {
        print substr(line, RSTART, RLENGTH) + 0
        next
      }
      if (line ~ /^#+[ \t]+自检/ && match(line, /[0-9]+[ \t]*条/)) {
        print substr(line, RSTART, RLENGTH) + 0
        next
      }
      while ((p = index(line, "自检")) > 0) {
        line = substr(line, p + length("自检"))
        rest = line
        sub(/^清单/, "", rest)
        # 当前数量声明：自检现在 N 条、自检共 N 条、自检为 N 条等。
        split("现在 目前 当前 共 一共 总共 合计 仍然 仍为 还有 有 为 是 已有", prefixes, " ")
        changed = 1
        while (changed) {
          changed = 0
          sub(/^[ \t:：]+/, "", rest)
          for (k in prefixes) {
            w = prefixes[k]
            if (index(rest, w) == 1) {
              rest = substr(rest, length(w)+1)
              changed = 1
            }
          }
        }
        if (match(rest, /^[0-9]+[ \t]*条/)) {
          print substr(rest, RSTART, RLENGTH) + 0
          next
        }
      }
    }'
}

declared=$(counts "$limits")
[ -n "$declared" ] || declared=$(counts "$checks")
if [ -z "$declared" ] && [ -r "$REPO_ROOT/$SKILL" ]; then
  declared=$(counts "$(cat "$REPO_ROOT/$SKILL")")
fi

if [ "$actual" -eq 0 ]; then
  fail "自检清单为空或找不到自检章节" "$SKILL"
elif [ -z "$declared" ]; then
  fail "找不到自检条数声明" "$SKILL：实际 $actual 条"
else
  mismatch=$(printf '%s\n' "$declared" | awk -v a="$actual" '$1+0 != a+0 {bad=1} END {print bad+0}')
  if [ "$mismatch" -eq 0 ]; then
    pass "自检清单条数一致（$actual 条）"
  else
    fail "自检清单条数不一致" "$SKILL：实际 $actual 条，声明 $(printf '%s' "$declared" | tr '\n' ' ')条"
  fi
fi

rules=$(section "铁律")
if [ -z "$rules" ]; then
  fail "找不到铁律章节" "$SKILL"
else
  missing=$(printf '%s\n' "$rules" | awk '
    /^[0-9]+[.)][ \t]+/ {
      match($0, /^[0-9]+/)
      seen[substr($0, 1, RLENGTH)+0] = 1
    }
    END {
      for (i=1; i<=11; i++) if (!(i in seen)) {
        printf "%s%d", (n++ ? ", " : ""), i
      }
    }')
  if [ -z "$missing" ]; then
    pass "铁律 1–11 编号齐全"
  else
    fail "铁律编号缺失" "$SKILL：缺少铁律 $missing"
  fi
fi

markers=""
[ -n "$(section "隐私铁则")" ] || markers="$markers缺少隐私铁则章节"$'\n'
if [ ! -r "$REPO_ROOT/$SKILL" ] || ! grep -Fq -- 'append-only' "$REPO_ROOT/$SKILL"; then
  markers="$markers缺少 append-only 标记"$'\n'
fi
if [ ! -r "$REPO_ROOT/$SKILL" ] || ! grep -Fq -- '自包含' "$REPO_ROOT/$SKILL"; then
  markers="$markers缺少自包含声明"$'\n'
fi
if [ -z "$markers" ]; then
  pass "核心红线标记仍在（隐私铁则、append-only、自包含）"
else
  fail "核心红线标记缺失" "$SKILL"$'\n'"${markers%$'\n'}"
fi

[ "$FAILED" -ne 0 ] || printf '全部 4 项检查通过。\n'
exit "$FAILED"
