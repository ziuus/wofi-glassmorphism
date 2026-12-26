#!/usr/bin/env bash
# Install only this user's Wofi config/style. No system or compositor changes.
set -euo pipefail
umask 077

fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }
usage() { printf 'Usage: bash install.sh [--dry-run|--help]\n'; }
dry_run=0
case "${1:-}" in
    '') ;;
    --dry-run) dry_run=1 ;;
    --help|-h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac
(( $# <= 1 )) || { usage >&2; exit 2; }
config_home="${XDG_CONFIG_HOME:-${HOME:?HOME is required}/.config}"
[[ "$config_home" == /* ]] || fail 'XDG_CONFIG_HOME must be an absolute path'
CONFIG_DIR="$config_home/wofi"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

source_for() {
    case "$1" in
        config) printf '%s/config' "$SCRIPT_DIR" ;;
        style.css) printf '%s/styles/style.css' "$SCRIPT_DIR" ;;
    esac
}

preflight() {
    [[ ! -L "$CONFIG_DIR" ]] || fail "Wofi config directory is a symlink; install manually after reviewing its target: $CONFIG_DIR"
    if [[ -e "$CONFIG_DIR" && ! -d "$CONFIG_DIR" ]]; then fail "Not a directory: $CONFIG_DIR"; fi
    for name in config style.css; do
        local source target
        source="$(source_for "$name")"
        target="$CONFIG_DIR/$name"
        [[ -f "$source" && -r "$source" ]] || fail "Missing theme source: $source"
        if [[ -L "$target" || ( -e "$target" && ! -f "$target" ) ]]; then
            fail "Refusing to replace a symlink or nonregular file: $target"
        fi
    done
}

preflight
if (( dry_run )); then
    printf 'Dry run: would install config and style.css into %s\n' "$CONFIG_DIR"
    printf 'Existing regular files would be backed up together in a unique directory before replacement. No files changed.\n'
    exit 0
fi
command -v wofi >/dev/null 2>&1 || fail 'Wofi is not installed; install it with your distribution package manager first.'
mkdir -p -- "$CONFIG_DIR"
preflight
lock_dir="$CONFIG_DIR/.glassmorphism-install.lock"
mkdir -- "$lock_dir" || fail "Another install may be active. Review existing lock: $lock_dir"
stage=''
backup=''
installed=()
committed=0

rollback() {
    local name target source ok=0
    for name in "${installed[@]}"; do
        target="$CONFIG_DIR/$name"
        source="$(source_for "$name")"
        # If an unrelated editor changed the file during the install, keep it
        # and leave the backup for review instead of blindly overwriting it.
        if ! cmp -s -- "$target" "$source"; then
            printf 'Could not safely roll back changed file: %s\n' "$target" >&2
            ok=1
        elif [[ -n "$backup" && -f "$backup/$name" ]]; then
            if ! cp -p -- "$backup/$name" "$stage/restore-$name" || ! mv -T -- "$stage/restore-$name" "$target"; then
                printf 'Rollback failed for %s; restore from backup manually.\n' "$target" >&2
                ok=1
            fi
        elif ! rm -- "$target"; then
            printf 'Could not remove newly installed file: %s\n' "$target" >&2
            ok=1
        fi
    done
    return "$ok"
}
cleanup() {
    local status=$?
    trap - EXIT
    if (( ! committed && ${#installed[@]} > 0 )); then
        rollback || printf 'Review the retained backup before retrying.\n' >&2
    fi
    if [[ -n "$stage" ]]; then rm -rf -- "$stage" || true; fi
    rmdir -- "$lock_dir" || true
    if (( status != 0 )) && [[ -n "$backup" ]]; then printf 'Backup retained: %s\n' "$backup" >&2; fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
preflight

if cmp -s -- "$SCRIPT_DIR/config" "$CONFIG_DIR/config" && cmp -s -- "$SCRIPT_DIR/styles/style.css" "$CONFIG_DIR/style.css"; then
    printf 'Theme already installed; existing files and backups left unchanged.\n'
    committed=1
    exit 0
fi

# Prepare both files before writing either destination. The stage is on the
# same filesystem so each replacement is an atomic rename on Linux.
stage="$(mktemp -d -- "$CONFIG_DIR/.glassmorphism-stage.XXXXXX")"
for name in config style.css; do
    cp -- "$(source_for "$name")" "$stage/$name"
done
if [[ -f "$CONFIG_DIR/config" || -f "$CONFIG_DIR/style.css" ]]; then
    backup="$(mktemp -d -- "$CONFIG_DIR/.glassmorphism-backup.XXXXXX")"
    for name in config style.css; do
        if [[ -f "$CONFIG_DIR/$name" ]]; then cp -p -- "$CONFIG_DIR/$name" "$backup/$name"; fi
    done
    printf 'Backup: %s\n' "$backup"
fi
preflight
for name in config style.css; do
    mv -T -- "$stage/$name" "$CONFIG_DIR/$name" || fail "Could not install $name; attempting rollback"
    installed+=("$name")
done
committed=1
printf 'Installed Wofi config and GTK3 style to %s\n' "$CONFIG_DIR"
printf 'Launch manually with: wofi --show drun\n'
printf 'Blur requires compatible compositor settings; none were detected or changed.\n'
