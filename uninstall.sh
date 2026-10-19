#!/usr/bin/env bash
# 撤销 install.sh 的改动：从备份恢复上游文件，删掉铺进去的自写模块。
# 只回滚插件目录，不动你的 cordis.patch.yml。
#
#   ./uninstall.sh qqbot2          # 用最近一次备份
#   ./uninstall.sh qqbot2 <备份目录>  # 指定某次备份
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PKG_NAME="@tencent-connect/dsh-qqbot"
DSH_HOME="${DSH_HOME:-$HOME/.dsh}"

die() { echo "错误：$*" >&2; exit 1; }

PROFILE="${1:-}"
[ -n "$PROFILE" ] || die "用法：./uninstall.sh <profile> [备份目录]"
PKG_DIR="$DSH_HOME/profiles/$PROFILE/node_modules/$PKG_NAME"
[ -d "$PKG_DIR/dist" ] || die "找不到插件目录：$PKG_DIR"

BAK="${2:-}"
if [ -z "$BAK" ]; then
    BAK="$(ls -1d "$HERE/.install-backup/"*/ 2>/dev/null | sort | tail -1 || true)"
    [ -n "$BAK" ] || die "没有找到任何备份（$HERE/.install-backup/）"
fi
[ -d "$BAK" ] || die "备份目录不存在：$BAK"
echo "使用备份：$BAK"

cd "$BAK"
n=0
while IFS= read -r -d '' f; do
    rel="${f#./}"
    mkdir -p "$PKG_DIR/dist/$(dirname "$rel")"
    cp -a "$f" "$PKG_DIR/dist/$rel"
    echo "  已还原 $rel"
    n=$((n + 1))
done < <(find . -type f -print0)
echo "共还原 $n 个文件"

for m in embed-launcher.js thesaurus-hint.js keyword-bypass.js; do
    if [ -f "$PKG_DIR/dist/local/$m" ]; then
        rm -f "$PKG_DIR/dist/local/$m"
        echo "  已删除 dist/local/$m"
    fi
done
rmdir "$PKG_DIR/dist/local" 2>/dev/null || true

echo
echo "已回滚。重启生效：dsh --profile $PROFILE"
