#!/usr/bin/env bash
# 把本项目对 @tencent-connect/dsh-qqbot 的改动安装进指定的 dsh profile。
#
#   ./install.sh                 # 自动检测（只找到一个装了插件的 profile 时）
#   ./install.sh qqbot2          # 指定 profile 名
#   ./install.sh -y qqbot2       # 不提问（版本不匹配也照打）
#   ./install.sh -n qqbot2       # 只检查能不能打，什么都不改
#
# 它做五件事：
#   1. 定位 profile 里的插件目录，核对版本号
#   2. 备份将被改动的上游文件到 .install-backup/<时间戳>/
#   3. 把 plugin-ext/ 下 3 个自写模块铺进 lib/local/
#   4. 给上游 6 个文件打补丁（主补丁 + 识图推理强度补丁）
#   5. profile 还没有 cordis.patch.yml 时，用示例生成一份（绝不覆盖已有配置）
#
# 它**不会**重启你的 bot。重启请自己来：dsh --profile <profile>
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PKG_NAME="@tencent-connect/dsh-qqbot"
WANT_VERSION="0.5.5"
DSH_HOME="${DSH_HOME:-$HOME/.dsh}"
PATCH_FILE="$HERE/patches/dsh-qqbot-${WANT_VERSION}-lib.patch"
PATCH_FILE2="$HERE/patches/dsh-qqbot-${WANT_VERSION}-vision-effort.patch"
TOUCHED=(config.js gateway/middleware-setup.js index.js transport/inbound.js transport/outbound.js media/vision-tool.js)

ASSUME_YES=0
DRY_RUN=0
PROFILE=""
while [ $# -gt 0 ]; do
    case "$1" in
        -y|--yes) ASSUME_YES=1; shift ;;
        -n|--dry-run) DRY_RUN=1; shift ;;
        -h|--help) sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        -*) echo "未知参数：$1" >&2; exit 2 ;;
        *) PROFILE="$1"; shift ;;
    esac
done

die() { echo "错误：$*" >&2; exit 1; }

# ── 1. 定位 profile ──────────────────────────────────────────────
if [ -z "$PROFILE" ]; then
    candidates=()
    if [ -d "$DSH_HOME/profiles" ]; then
        for d in "$DSH_HOME"/profiles/*/; do
            [ -d "${d}node_modules/$PKG_NAME" ] && candidates+=("$(basename "$d")")
        done
    fi
    case "${#candidates[@]}" in
        0) die "在 $DSH_HOME/profiles/ 下没找到装了 $PKG_NAME 的 profile。
      请先建好 profile 并安装插件：npm i $PKG_NAME@$WANT_VERSION" ;;
        1) PROFILE="${candidates[0]}"; echo "自动检测到 profile：$PROFILE" ;;
        *) echo "找到多个装了插件的 profile：${candidates[*]}"; die "请显式指定一个，例如：./install.sh ${candidates[0]}" ;;
    esac
fi

PKG_DIR="$DSH_HOME/profiles/$PROFILE/node_modules/$PKG_NAME"
[ -d "$PKG_DIR/lib" ] || die "找不到插件目录：$PKG_DIR"
[ -f "$PATCH_FILE" ] || die "找不到补丁：$PATCH_FILE"

# ── 2. 核对版本 ─────────────────────────────────────────────────
HAVE_VERSION="$(python3 -c "import json,sys;print(json.load(open('$PKG_DIR/package.json'))['version'])" 2>/dev/null || echo "?")"
echo "插件目录：$PKG_DIR"
echo "插件版本：$HAVE_VERSION（补丁按 $WANT_VERSION 生成）"
if [ "$HAVE_VERSION" != "$WANT_VERSION" ]; then
    echo "注意：版本不一致：上游若改写过同样这几个文件，补丁可能打不上；即使打上了也请自己测一遍。"
    if [ "$ASSUME_YES" != 1 ] && [ "$DRY_RUN" != 1 ]; then
        read -r -p "仍然继续？[y/N] " ans
        [ "$ans" = "y" ] || [ "$ans" = "Y" ] || exit 1
    fi
fi

# ── 3. 备份 ─────────────────────────────────────────────────────
BAK="$HERE/.install-backup/$(date +%Y%m%d-%H%M%S)"
if [ "$DRY_RUN" != 1 ]; then
    mkdir -p "$BAK"
    for f in "${TOUCHED[@]}"; do
        if [ -f "$PKG_DIR/lib/$f" ]; then
            mkdir -p "$BAK/$(dirname "$f")"
            cp -a "$PKG_DIR/lib/$f" "$BAK/$f"
        fi
    done
    echo "已备份 ${#TOUCHED[@]} 个文件到 $BAK"
fi

# ── 4. 铺自写模块 ───────────────────────────────────────────────
if [ "$DRY_RUN" != 1 ]; then
    mkdir -p "$PKG_DIR/lib/local"
    cp -a "$HERE/plugin-ext/"*.js "$PKG_DIR/lib/local/"
    echo "已铺入 $(ls "$HERE/plugin-ext/"*.js | wc -l) 个自写模块到 lib/local/"
fi

# ── 5. 打补丁 ───────────────────────────────────────────────────
cd "$PKG_DIR"
if git apply --check -p1 "$PATCH_FILE" 2>/dev/null; then
    if [ "$DRY_RUN" = 1 ]; then
        echo "补丁可以干净应用（dry-run，未改动任何文件）"
        exit 0
    fi
    git apply -p1 "$PATCH_FILE"
    echo "补丁已应用（git apply）"
elif patch -p1 --dry-run --forward <"$PATCH_FILE" >/dev/null 2>&1; then
    # git 不存在或拒绝时的退路
    if [ "$DRY_RUN" = 1 ]; then
        echo "补丁可以应用（patch，带模糊匹配；dry-run，未改动任何文件）"
        exit 0
    fi
    patch -p1 --forward <"$PATCH_FILE"
    echo "补丁已应用（patch）"
else
    cat >&2 <<EOF
错误：补丁打不上。可能原因：
  · 插件版本不是 $WANT_VERSION（当前 $HAVE_VERSION），上游改了这几个文件
  · 你之前已经打过一次（重复安装不用再打；要撤销见 uninstall.sh）
  · 插件目录被手动改过
已做的备份在：$BAK
EOF
    exit 1
fi

# ── 5b. 识图推理强度补丁（config.js + media/vision-tool.js） ──
[ -f "$PATCH_FILE2" ] || die "找不到补丁：$PATCH_FILE2"
if git apply --check -p1 "$PATCH_FILE2" 2>/dev/null; then
    if [ "$DRY_RUN" = 1 ]; then
        echo "识图补丁可以干净应用（dry-run）"
        exit 0
    fi
    git apply -p1 "$PATCH_FILE2"
    echo "识图补丁已应用（git apply）"
elif patch -p1 --dry-run --forward <"$PATCH_FILE2" >/dev/null 2>&1; then
    if [ "$DRY_RUN" = 1 ]; then
        echo "识图补丁可以应用（patch，带模糊匹配；dry-run）"
        exit 0
    fi
    patch -p1 --forward <"$PATCH_FILE2"
    echo "识图补丁已应用（patch）"
else
    echo "注意：识图补丁打不上（可能已打过或上游改过 media/vision-tool.js），主补丁不受影响" >&2
fi

# ── 6. 配置文件 ─────────────────────────────────────────────────
CFG="$DSH_HOME/profiles/$PROFILE/cordis.patch.yml"
# `dsh plugin --profile` 新建 profile 时会先写一份「只有注释」的 cordis.patch.yml，
# 所以「文件存在」不等于「有配置」：只有注释/空行的一律当成没有，照旧生成模板。
has_real_config() {
    [ -f "$1" ] || return 1
    local body
    body="$(grep -vE '^[[:space:]]*(#|$)' "$1" | tr -d '[:space:]')"
    [ -n "$body" ] && [ "$body" != "[]" ] && [ "$body" != "{}" ]
}
if has_real_config "$CFG"; then
    echo
    echo "已存在配置：$CFG（没有动它）"
    echo "  要启用新功能，请手动确认这几项：groupSampleRate / groupKeywordBypass /"
    echo "  bubbleSplit / bubbleMax / streaming: false / historyLimit"
    echo "  完整的字段说明见 config/cordis.patch.yml.example 与 docs/tuning.md"
else
    [ -f "$CFG" ] && cp -a "$CFG" "$CFG.comment-only.bak"
    cp -a "$HERE/config/cordis.patch.yml.example" "$CFG"
    echo
    echo "已生成配置模板：$CFG"
    echo "  注意：请先改里面的 cwd，并填好 QQ 凭据（建议用 __FROM_ENV__ 走环境变量）"
fi

echo
echo "安装完成。接下来："
echo "  1) 编辑 $CFG（cwd / 凭据 / 人设）"
echo "  2) cd embed && ./setup.sh        # 装本地语义检索服务（约 2 分钟）"
echo "  3) dsh --profile $PROFILE        # 重启生效"
echo
echo "不想用了：./uninstall.sh $PROFILE"
