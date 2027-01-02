#!/usr/bin/env bash
# 把本仓库 git 跟踪的技能软链到 Codex 的技能发现目录（~/.agents/skills）。
#
# 幂等：可重复执行；只增/删指向本仓库的软链，不覆盖用户自己的实体技能目录。
# 另外会识别 ~/.codex/skills 下与跟踪技能同名的实体旧副本（会遮蔽/重复新版本），
# 把它挪到备份目录而不是直接删除。
#
# 用法：
#   scripts/sync-codex-skills.sh           # 同步（创建/纠正软链 + 清理不再跟踪的软链）
#   scripts/sync-codex-skills.sh --check   # 只检查不写入；存在漂移时退出码 1
#   scripts/sync-codex-skills.sh --help
#
# 环境变量：
#   AGENTS_SKILLS_DIR        目标目录（默认 ~/.agents/skills）
#   CODEX_HOME               Codex 主目录（默认 ~/.codex）
#   WORKBUDDY_SKILLS_BACKUP  旧副本备份根目录（默认 ~/.workbuddy/skills-backup）

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="${SRC:-$(cd "$SCRIPT_DIR/.." && pwd)}"
DEST="${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}"
CODEX_SKILLS="${CODEX_HOME:-$HOME/.codex}/skills"
BACKUP_ROOT="${WORKBUDDY_SKILLS_BACKUP:-$HOME/.workbuddy/skills-backup}"

MODE="sync"
case "${1:-}" in
  --check) MODE="check" ;;
  -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
  "") ;;
  *) echo "unknown arg: $1 (try --help)" >&2; exit 2 ;;
esac

if [ ! -d "$SRC/.git" ] && ! git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
  echo "not a git repository: $SRC" >&2
  exit 1
fi

# 顶层目录里被 git 跟踪的 SKILL.md 即一个受管技能（_shared / _evals 等无 SKILL.md，自然排除）
tracked="$(git -C "$SRC" ls-files -- '*/SKILL.md' | awk -F/ 'NF==2 {print $1}' | sort -u)"
if [ -z "$tracked" ]; then
  echo "no tracked skills found in $SRC" >&2
  exit 1
fi

backup_dir="$BACKUP_ROOT/$(date +%Y%m%d-%H%M%S)-$$-codex-stale"
created=0 relinked=0 already=0 collided=0 moved=0 pruned=0 drift=0

if [ "$MODE" = "sync" ]; then
  mkdir -p "$DEST"
fi

while IFS= read -r name; do
  want="$SRC/$name"
  link="$DEST/$name"

  if [ ! -f "$want/SKILL.md" ]; then
    echo "warn   $name: tracked but SKILL.md missing on disk, skipped" >&2
    continue
  fi

  # 1) ~/.codex/skills 下的同名实体副本是陈旧的复制品，会与 ~/.agents/skills 里的新版本冲突
  if [ -e "$CODEX_SKILLS/$name" ] && [ ! -L "$CODEX_SKILLS/$name" ]; then
    if [ "$MODE" = "sync" ]; then
      mkdir -p "$backup_dir"
      mv "$CODEX_SKILLS/$name" "$backup_dir/$name"
      moved=$((moved + 1))
      echo "moved  $name: stale copy ~/.codex/skills/$name -> $backup_dir/$name"
    else
      echo "DRIFT  $name: stale real copy at $CODEX_SKILLS/$name (would be moved to backup)"
      drift=$((drift + 1))
    fi
  fi

  # 2) 目标目录里的软链/实体目录处理
  if [ -L "$link" ]; then
    current="$(readlink "$link")"
    if [ "$current" = "$want" ]; then
      already=$((already + 1))
    elif [ "$MODE" = "sync" ]; then
      rm "$link"
      ln -s "$want" "$link"
      relinked=$((relinked + 1))
      echo "relink $name: $current -> $want"
    else
      echo "DRIFT  $name: symlink points to $current, expected $want"
      drift=$((drift + 1))
    fi
  elif [ -e "$link" ]; then
    # 实体目录/文件：可能是用户自己的同名技能，不擅自覆盖
    echo "warn   $name: $link exists as a real directory/file, left untouched" >&2
    collided=$((collided + 1))
  else
    if [ "$MODE" = "sync" ]; then
      ln -s "$want" "$link"
      created=$((created + 1))
      echo "link   $name -> $want"
    else
      echo "DRIFT  $name: missing link $link"
      drift=$((drift + 1))
    fi
  fi
done <<< "$tracked"

# 3) 清理指向本仓库、但对应技能已不再被跟踪（或已删除）的悬空软链
if [ -d "$DEST" ]; then
  shopt -s nullglob
  for link in "$DEST"/*; do
    if [ ! -L "$link" ]; then
      continue
    fi
    name="$(basename "$link")"
    target="$(readlink "$link")"
    case "$target" in
      "$SRC"/*) ;;
      *) continue ;;
    esac
    if printf '%s\n' "$tracked" | grep -qxF "$name"; then
      continue
    fi
    if [ "$MODE" = "sync" ]; then
      rm "$link"
      pruned=$((pruned + 1))
      echo "prune  $name: no longer tracked"
    else
      echo "DRIFT  $name: dangling link to untracked skill"
      drift=$((drift + 1))
    fi
  done
  shopt -u nullglob
fi

echo "----"
echo "tracked: $(printf '%s\n' "$tracked" | wc -l | tr -d ' ')  dest: $DEST"
if [ "$MODE" = "sync" ]; then
  echo "created=$created relinked=$relinked already=$already moved=$moved pruned=$pruned collided=$collided"
  if [ "$collided" -gt 0 ]; then
    echo "note: $collided real entries in $DEST blocked linking; resolve them manually" >&2
    exit 1
  fi
  if [ "$moved" -gt 0 ]; then
    echo "note: stale ~/.codex/skills copies backed up to $backup_dir"
  fi
else
  echo "drift=$drift collided=$collided"
  if [ "$drift" -gt 0 ] || [ "$collided" -gt 0 ]; then
    exit 1
  fi
  echo "in sync"
fi
