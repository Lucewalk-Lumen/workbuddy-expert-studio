#!/bin/sh
# POSIX fail-closed wrapper for the lead PreToolUse hook.
deny() {
    printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"LG-WRAPPER: guard unavailable or failed; denied closed"}}'
}

if [ "$#" -ne 0 ]; then
    deny
    exit 2
fi

# The platform expands CODEBUDDY_PLUGIN_ROOT in the hook command, but it need
# not export that variable to this child process. Resolve the same package
# root from this script's own absolute/relative path instead.
case $0 in
    */*) script_dir=${0%/*} ;;
    *) script_dir=. ;;
esac
if ! pkg_root=$(CDPATH= cd "$script_dir/.." && pwd); then
    deny
    exit 2
fi
if [ ! -f "$pkg_root/scripts/lead_guard.py" ]; then
    deny
    exit 2
fi
if ! command -v python3 >/dev/null 2>&1; then
    deny
    exit 2
fi

python3 "$pkg_root/scripts/lead_guard.py"
rc=$?
if [ "$rc" -ne 0 ]; then
    deny
    exit 2
fi
exit 0
