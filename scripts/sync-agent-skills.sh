#!/usr/bin/env bash
# 把本仓库 git 跟踪的技能软链到各 coding agent 的技能发现目录，仓库保持唯一源。
#
# 目标（默认同步全部已安装的宿主，值可用 --target 收窄）：
#   codex     -> ~/.agents/skills       （Codex 读取；pi 与 dsh 也会读这个共享目录）
#   pi        -> ~/.pi/agent/skills
#   claude    -> ~/.claude/skills
#   dsh       -> ~/.dsh/skills
#   copilot   -> ~/.copilot/skills
#   codebuddy -> ~/.codebuddy/skills
#   opencode  -> ~/.config/opencode/skills
#
# 幂等：可重复执行。只增/改/删指向本仓库的软链；目标处（或 ~/.codex/skills 下）
# 与跟踪技能同名的实体旧副本，会先挪到备份目录再建软链，可逆不丢数据。
# 宿主不存在（CLI 型找不到可执行文件；copilot/codebuddy 无配置根目录）则跳过，不算漂移。
#
# 用法：
#   scripts/sync-agent-skills.sh                        # 同步全部已安装宿主
#   scripts/sync-agent-skills.sh --target pi,claude     # 只同步指定宿主
#   scripts/sync-agent-skills.sh --check                # 只检查不写入，有漂移退出码 1
#   scripts/sync-agent-skills.sh --help
#
# 环境变量（覆盖默认路径）：
#   AGENTS_SKILLS_DIR PI_SKILLS_DIR CLAUDE_SKILLS_DIR DSH_SKILLS_DIR
#   COPILOT_SKILLS_DIR CODEBUDDY_SKILLS_DIR OPENCODE_SKILLS_DIR
#   CODEX_HOME WORKBUDDY_SKILLS_BACKUP

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="${SRC:-$(cd "$SCRIPT_DIR/.." && pwd)}"
CODEX_HOME_DIR="${CODEX_HOME:-$HOME/.codex}"
BACKUP_ROOT="${WORKBUDDY_SKILLS_BACKUP:-$HOME/.workbuddy/skills-backup}"
BACKUP_DIR="$BACKUP_ROOT/$(date +%Y%m%d-%H%M%S)-$$-agent-skills"

ALL_HOSTS="codex,pi,claude,dsh,copilot,codebuddy,opencode"
MODE="sync"
TARGETS=""

while [ $# -gt 0 ]; do
  case "$1" in
    --check) MODE="check" ;;
    -t|--target)
      if [ $# -lt 2 ]; then echo "--target needs a value" >&2; exit 2; fi
      TARGETS="${TARGETS:+$TARGETS,}$2"
      shift
      ;;
    --target=*)
      TARGETS="${TARGETS:+$TARGETS,}${1#*=}"
      ;;
    -h|--help) sed -n '2,26p' "$0"; exit 0 ;;
    *) echo "unknown arg: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done

if [ -z "$TARGETS" ]; then
  TARGETS="$ALL_HOSTS"
fi

dest_for() {
  case "$1" in
    codex)     printf '%s\n' "${AGENTS_SKILLS_DIR:-$HOME/.agents/skills}" ;;
    pi)        printf '%s\n' "${PI_SKILLS_DIR:-$HOME/.pi/agent/skills}" ;;
    claude)    printf '%s\n' "${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}" ;;
    dsh)       printf '%s\n' "${DSH_SKILLS_DIR:-$HOME/.dsh/skills}" ;;
    copilot)   printf '%s\n' "${COPILOT_SKILLS_DIR:-$HOME/.copilot/skills}" ;;
    codebuddy) printf '%s\n' "${CODEBUDDY_SKILLS_DIR:-$HOME/.codebuddy/skills}" ;;
    opencode)  printf '%s\n' "${OPENCODE_SKILLS_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/opencode/skills}" ;;
    *) return 1 ;;
  esac
}

# 在 PATH 及常见安装位置查找宿主 CLI，找到则打印其路径
find_host_bin() {
  local name="$1" p
  if p="$(command -v "$name" 2>/dev/null)" && [ -x "$p" ]; then
    printf '%s\n' "$p"
    return 0
  fi
  for p in \
    "$HOME/.bun/bin/$name" \
    "$HOME/.local/bin/$name" \
    "$HOME/.npm-global/bin/$name" \
    "$HOME/.opencode/bin/$name" \
    "$HOME/.local/share/opencode/bin/$name" \
    "$HOME/.config/opencode/bin/$name" \
    "$HOME/Library/pnpm/$name" \
    "$HOME/.volta/bin/$name" \
    "$HOME/.asdf/shims/$name" \
    "$HOME/.nvm/versions/node"/*/bin/"$name" \
    "$HOME/.codex/packages/app-server-daemon/current/$name" \
    /opt/homebrew/bin/"$name" \
    /usr/local/bin/"$name"
  do
    if [ -x "$p" ]; then
      printf '%s\n' "$p"
      return 0
    fi
  done
  return 1
}

# 宿主是否真实存在：
#   CLI 型（codex/pi/claude/dsh/opencode）→ 必须能找到同名可执行文件
#   IDE 扩展型（copilot/codebuddy，通常无独立 CLI）→ 其配置根目录存在即视为已安装
host_installed() {
  local host="$1"
  case "$host" in
    copilot|codebuddy)
      find_host_bin "$host" >/dev/null || [ -d "$(dirname "$(dest_for "$host")")" ]
      ;;
    *)
      find_host_bin "$host" >/dev/null
      ;;
  esac
}

if [ ! -d "$SRC/.git" ] && ! git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
  echo "not a git repository: $SRC" >&2
  exit 1
fi

# 顶层目录里被 git 跟踪的 SKILL.md 即一个受管技能（_shared / _evals / scripts 等无 SKILL.md，自然排除）
tracked="$(git -C "$SRC" ls-files -- '*/SKILL.md' | awk -F/ 'NF==2 {print $1}' | sort -u)"
if [ -z "$tracked" ]; then
  echo "no tracked skills found in $SRC" >&2
  exit 1
fi
tracked_count="$(printf '%s\n' "$tracked" | wc -l | tr -d ' ')"

total_created=0 total_relinked=0 total_moved=0 total_pruned=0 total_drift=0

# 把 $1 挪进备份目录的 $2 子目录（保留原名），仅 sync 模式调用
backup_move() {
  local src_path="$1" bucket="$2" name
  name="$(basename "$src_path")"
  mkdir -p "$BACKUP_DIR/$bucket"
  mv "$src_path" "$BACKUP_DIR/$bucket/$name"
  echo "moved  $name: $src_path -> $BACKUP_DIR/$bucket/$name"
}

IFS=',' read -r -a target_list <<< "$TARGETS"
for host in "${target_list[@]}"; do
  dest="$(dest_for "$host")" || { echo "unknown target: $host" >&2; exit 2; }
  # 宿主不存在则跳过（只跳过，不算漂移）
  if ! host_installed "$host"; then
    case "$host" in
      copilot|codebuddy) echo "skip   $host: $(dirname "$dest") not found" ;;
      *) echo "skip   $host: CLI '$host' not found" ;;
    esac
    continue
  fi

  echo "== $host -> $dest"
  created=0 relinked=0 already=0 moved=0 pruned=0 drift=0

  if [ "$MODE" = "sync" ]; then
    mkdir -p "$dest"
  fi

  while IFS= read -r name; do
    want="$SRC/$name"
    link="$dest/$name"

    if [ ! -f "$want/SKILL.md" ]; then
      echo "warn   $host/$name: tracked but SKILL.md missing on disk, skipped" >&2
      continue
    fi

    # 1) Codex 专属：~/.codex/skills 下的同名实体副本是旧式复制品，会被优先命中或与新版本冲突
    if [ "$host" = "codex" ] && [ -e "$CODEX_HOME_DIR/skills/$name" ] && [ ! -L "$CODEX_HOME_DIR/skills/$name" ]; then
      if [ "$MODE" = "sync" ]; then
        backup_move "$CODEX_HOME_DIR/skills/$name" "codex-legacy"
        moved=$((moved + 1))
      else
        echo "DRIFT  $host/$name: legacy real copy at $CODEX_HOME_DIR/skills/$name"
        drift=$((drift + 1))
      fi
    fi

    # 2) 目标槽位处理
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
        echo "DRIFT  $host/$name: symlink points to $current, expected $want"
        drift=$((drift + 1))
      fi
    elif [ -e "$link" ]; then
      # 同名实体目录/文件：旧的复制品副本。挪到备份后建链，可逆。
      if [ "$MODE" = "sync" ]; then
        backup_move "$link" "$host"
        moved=$((moved + 1))
        ln -s "$want" "$link"
        created=$((created + 1))
        echo "link   $name -> $want"
      else
        echo "DRIFT  $host/$name: real directory/file occupies $link (would be backed up then linked)"
        drift=$((drift + 1))
      fi
    else
      if [ "$MODE" = "sync" ]; then
        ln -s "$want" "$link"
        created=$((created + 1))
        echo "link   $name -> $want"
      else
        echo "DRIFT  $host/$name: missing link $link"
        drift=$((drift + 1))
      fi
    fi
  done <<< "$tracked"

  # 3) 清理指向本仓库、但目标已不存在的悬空软链（技能被删除/改名后留下）
  if [ -d "$dest" ]; then
    shopt -s nullglob
    for link in "$dest"/*; do
      if [ ! -L "$link" ]; then
        continue
      fi
      target="$(readlink "$link")"
      case "$target" in
        "$SRC"/*) ;;
        *) continue ;;
      esac
      if [ -e "$link" ]; then
        continue
      fi
      name="$(basename "$link")"
      if [ "$MODE" = "sync" ]; then
        rm "$link"
        pruned=$((pruned + 1))
        echo "prune  $name: dangling link (target gone)"
      else
        echo "DRIFT  $host/$name: dangling link"
        drift=$((drift + 1))
      fi
    done
    shopt -u nullglob
  fi

  echo "   tracked=$tracked_count already=$already created=$created relinked=$relinked moved=$moved pruned=$pruned drift=$drift"
  total_created=$((total_created + created))
  total_relinked=$((total_relinked + relinked))
  total_moved=$((total_moved + moved))
  total_pruned=$((total_pruned + pruned))
  total_drift=$((total_drift + drift))
done

echo "===="
if [ "$MODE" = "sync" ]; then
  echo "done: created=$total_created relinked=$total_relinked moved=$total_moved pruned=$total_pruned"
  if [ "$total_moved" -gt 0 ]; then
    echo "note: old real copies backed up to $BACKUP_DIR"
  fi
else
  echo "drift=$total_drift"
  if [ "$total_drift" -gt 0 ]; then
    exit 1
  fi
  echo "in sync"
fi
