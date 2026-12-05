#!/usr/bin/env python3
"""Fail-closed PreToolUse policy for the Expert Studio team lead.

The hook reads one JSON event from stdin and writes one hookSpecificOutput
JSON object. Policy denials are normal hook results (exit 0); malformed input,
unknown tools, policy errors, and wrapper failures never produce an allow.
Only Python's standard library is used.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys

PKG_ROOT = Path(__file__).resolve().parent.parent
GUARD_VERSION = "1.2.2"
RUN_ID_RE = re.compile(r"^\d{8}-\d{6}-[a-z]{2,16}(?:-b\d+)?$")
STAGE_DIRS = {
    "01-诊断", "02-设计", "03-源码", "04-门禁", "05-审计",
    "06-打包", "07-放行", "08-版本", "09-沉淀",
}
READ_ONLY_TOOLS = {"Read", "Grep", "Glob"}
ORCHESTRATION_TOOLS = {
    "TeamCreate", "TeamDelete", "TaskCreate", "TaskGet", "TaskList",
    "TaskUpdate", "TaskOutput", "TaskStop", "AskUserQuestion", "ToolSearch",
    "present_files",
}
SHELL_META = set(";&|><`$()\\\n\r\t'\"*?[]{}!~#")


class PolicyError(Exception):
    """A configuration or event shape that must fail closed."""


def _manifest_policy():
    try:
        with (PKG_ROOT / ".codebuddy-plugin" / "plugin.json").open(
                encoding="utf-8") as fh:
            meta = json.load(fh)
        lead = meta["agentName"]
        team = meta["teamInfo"]
        members = team["memberAgents"]
        if (not isinstance(lead, str) or not lead or not isinstance(members, list)
                or len(members) != 6 or len(set(members)) != 6
                or not all(isinstance(m, str) and m for m in members)
                or lead in members or team.get("leadAgent") != lead):
            raise PolicyError("LG-CFG: manifest lead/member policy is invalid")
        return lead, frozenset(members)
    except PolicyError:
        raise
    except Exception as exc:
        raise PolicyError("LG-CFG: cannot load a valid team manifest") from exc


def _deny(reason):
    return {"decision": "deny", "reason": reason}


def _allow(reason):
    return {"decision": "allow", "reason": reason}


def _run_root(path):
    """Return the validated run root for a path inside agent-dev, else None."""
    try:
        resolved = Path(path).expanduser().resolve(strict=False)
    except Exception:
        return None
    candidates = [resolved, *resolved.parents]
    for candidate in candidates:
        if (RUN_ID_RE.fullmatch(candidate.name)
                and candidate.parent.name == "agent-dev"):
            try:
                resolved.relative_to(candidate)
            except ValueError:
                return None
            return candidate
    return None


def _allowed_control_file(raw_path):
    if not isinstance(raw_path, str) or not raw_path or not os.path.isabs(raw_path):
        return False
    try:
        path = Path(raw_path).expanduser().resolve(strict=False)
        root = _run_root(path)
        if root is None:
            return False
        rel = path.relative_to(root)
        parts = rel.parts
        if parts == ("00-需求", "REQUIREMENTS.md"):
            return True
        if parts == ("00-需求", "CHANGES.md"):
            return True
        return len(parts) == 2 and parts[0] in STAGE_DIRS and parts[1] == "STATUS.md"
    except Exception:
        return False


def _allowed_mkdir(raw_path):
    if not isinstance(raw_path, str) or not raw_path or not os.path.isabs(raw_path):
        return False
    try:
        path = Path(raw_path).expanduser().resolve(strict=False)
        root = _run_root(path)
        if root is None:
            return False
        rel = path.relative_to(root)
        if not rel.parts:
            return True
        return all(part not in ("", ".", "..") for part in rel.parts)
    except Exception:
        return False


def _bash_decision(tool_input):
    if not isinstance(tool_input, dict) or tool_input.get("dangerouslyDisableSandbox"):
        return _deny("LG-BASH: sandbox bypass or malformed Bash input")
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        return _deny("LG-BASH: missing command")
    if any(char in SHELL_META for char in command):
        return _deny("LG-BASH: shell metacharacters are not allowed")
    argv = command.split()
    if argv == ["pwd"] or argv == ["date"] or command == "date +%Y%m%d-%H%M%S":
        return _allow("LG-BASH: read-only orchestration command")
    if argv and argv[0] == "ls":
        args = argv[1:]
        paths = [a for a in args if not a.startswith("-")]
        options = [a for a in args if a.startswith("-")]
        if (len(paths) <= 1 and len(args) == len(paths) + len(options)
                and all(opt in {"-l", "-a", "-la", "-al", "-h"} for opt in options)):
            return _allow("LG-BASH: read-only directory inspection")
        return _deny("LG-BASH: unsupported ls arguments")
    if len(argv) == 3 and argv[:2] == ["mkdir", "-p"] and _allowed_mkdir(argv[2]):
        return _allow("LG-BASH: run workspace directory creation")
    return _deny("LG-BASH: only pwd/date/ls and run-workspace mkdir -p are allowed")


def _agent_decision(tool_input, lead, members):
    if not isinstance(tool_input, dict):
        return _deny("LG-AGENT: missing member identity")
    name = tool_input.get("name")
    subagent_type = tool_input.get("subagent_type")
    if not isinstance(name, str) or not isinstance(subagent_type, str):
        return _deny("LG-AGENT: both name and subagent_type are required")
    if name != subagent_type:
        return _deny("LG-AGENT: conflicting member identity fields")
    if name == lead:
        return _deny("LG-AGENT: lead cannot spawn itself")
    if name not in members:
        return _deny("LG-AGENT: only the six manifest members may be delegated")
    return _allow("LG-AGENT: manifest member delegation")


def _send_message_decision(tool_input, lead, members):
    if not isinstance(tool_input, dict):
        return _deny("LG-MSG: malformed message")
    kind = tool_input.get("type", "message")
    if kind == "broadcast":
        return _allow("LG-MSG: team broadcast")
    if kind not in {"message", "shutdown_request", "shutdown_response", "plan_approval_response"}:
        return _deny("LG-MSG: unknown message type")
    recipient = tool_input.get("recipient")
    if not isinstance(recipient, str) or recipient == lead or recipient not in members:
        return _deny("LG-MSG: recipient must be one of the six members")
    return _allow("LG-MSG: member communication")


def evaluate(tool_name, tool_input, lead, members, nested=False):
    """Evaluate one tool call against the closed-world lead policy."""
    if not isinstance(tool_name, str) or not tool_name or not isinstance(tool_input, dict):
        return _deny("LG-INPUT: tool name and object input are required")
    if tool_name in READ_ONLY_TOOLS or tool_name in ORCHESTRATION_TOOLS:
        return _allow("LG-ORCH: orchestration/read-only tool")
    if tool_name == "Agent":
        return _agent_decision(tool_input, lead, members)
    if tool_name == "SendMessage":
        return _send_message_decision(tool_input, lead, members)
    if tool_name == "DeferExecuteTool":
        if nested:
            return _deny("LG-DEFER: nested deferred execution is not allowed")
        actual = tool_input.get("toolName")
        params = tool_input.get("params")
        if not isinstance(actual, str) or actual == "DeferExecuteTool" or not isinstance(params, dict):
            return _deny("LG-DEFER: actual toolName and params are required")
        return evaluate(actual, params, lead, members, nested=True)
    if tool_name in {"Write", "Edit"}:
        if _allowed_control_file(tool_input.get("file_path")):
            return _allow("LG-FILE: run requirements/changes/STATUS only")
        return _deny("LG-FILE: package source and member artifacts are lead-write denied")
    if tool_name == "Bash":
        return _bash_decision(tool_input)
    return _deny("LG-UNKNOWN: unknown or professional tools are denied by default")


def decide_payload(payload):
    try:
        if not isinstance(payload, dict):
            return _deny("LG-INPUT: event must be a JSON object")
        lead, members = _manifest_policy()
        tool_name = payload.get("tool_name")
        tool_input = payload.get("tool_input")
        if tool_name is None and "toolName" in payload:
            tool_name = payload.get("toolName")
        if tool_input is None and "toolInput" in payload:
            tool_input = payload.get("toolInput")
        return evaluate(tool_name, tool_input, lead, members)
    except Exception:
        return _deny("LG-ERROR: policy evaluation failed closed")


def hook_output(result):
    decision = result.get("decision") if result.get("decision") in {"allow", "deny"} else "deny"
    reason = result.get("reason") or "LG-ERROR: invalid policy result"
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }


def _self_test_cases():
    run = "/tmp/agent-dev/20261101-220908-leadfix"
    actual_run = "/tmp/agent-dev/20261101-220908-leadguard"
    cases = [
        ("actual run requirements allowed", "Write", {"file_path": actual_run + "/00-需求/REQUIREMENTS.md"}, "allow"),
        ("actual run STATUS allowed", "Write", {"file_path": actual_run + "/04-门禁/STATUS.md"}, "allow"),
        ("actual run mkdir allowed", "Bash", {"command": "mkdir -p " + actual_run + "/04-门禁"}, "allow"),
        ("17-letter run short word denied", "Write", {"file_path": "/tmp/agent-dev/20261101-220908-abcdefghijklmnopq/00-需求/REQUIREMENTS.md"}, "deny"),
        ("read orchestration", "Read", {"file_path": "/tmp/x"}, "allow"),
        ("team orchestration", "TeamCreate", {}, "allow"),
        ("professional Write denied", "Write", {"file_path": run + "/03-源码/实现报告.md"}, "deny"),
        ("professional Bash denied", "Bash", {"command": "python3 -c pass"}, "deny"),
        ("shell composition denied", "Bash", {"command": "pwd; date"}, "deny"),
        ("Web denied", "WebSearch", {"query": "x"}, "deny"),
        ("run requirements allowed", "Write", {"file_path": run + "/00-需求/REQUIREMENTS.md"}, "allow"),
        ("run changes allowed", "Edit", {"file_path": run + "/00-需求/CHANGES.md"}, "allow"),
        ("run STATUS allowed", "Write", {"file_path": run + "/04-门禁/STATUS.md"}, "allow"),
        ("package source denied", "Edit", {"file_path": "/tmp/workbuddy-expert-studio/scripts/verify.py"}, "deny"),
        ("member artifact denied", "Write", {"file_path": run + "/05-审计/审计报告.md"}, "deny"),
        ("relative control path denied", "Write", {"file_path": "00-需求/REQUIREMENTS.md"}, "deny"),
        ("spawn lead denied", "Agent", {"name": "workbuddy-expert-studio-team-lead", "subagent_type": "workbuddy-expert-studio-team-lead"}, "deny"),
        ("unknown member denied", "Agent", {"name": "unknown", "subagent_type": "unknown"}, "deny"),
        ("conflicting member denied", "Agent", {"name": "agent-engineer", "subagent_type": "agent-auditor"}, "deny"),
        ("unknown tool denied", "FutureTool", {}, "deny"),
        ("case variant denied", "websearch", {}, "deny"),
        ("defer Web bypass denied", "DeferExecuteTool", {"toolName": "WebSearch", "params": {}}, "deny"),
        ("defer Write bypass denied", "DeferExecuteTool", {"toolName": "Write", "params": {"file_path": "/tmp/pkg/a.py"}}, "deny"),
        ("nested defer denied", "DeferExecuteTool", {"toolName": "DeferExecuteTool", "params": {}}, "deny"),
        ("defer unknown denied", "DeferExecuteTool", {"toolName": "NoSuchTool", "params": {}}, "deny"),
        ("pwd allowed", "Bash", {"command": "pwd"}, "allow"),
        ("date allowed", "Bash", {"command": "date"}, "allow"),
        ("run-id date allowed", "Bash", {"command": "date +%Y%m%d-%H%M%S"}, "allow"),
        ("other date format denied", "Bash", {"command": "date +%Y"}, "deny"),
        ("ls allowed", "Bash", {"command": "ls -la /tmp"}, "allow"),
        ("run mkdir allowed", "Bash", {"command": "mkdir -p " + run + "/00-需求"}, "allow"),
        ("other mkdir denied", "Bash", {"command": "mkdir -p /tmp/other"}, "deny"),
        ("sandbox bypass denied", "Bash", {"command": "pwd", "dangerouslyDisableSandbox": True}, "deny"),
    ]
    return cases


def self_test():
    """Return a list of failures; an empty list means all assertions passed."""
    failures = []
    lead, members = _manifest_policy()
    cases = _self_test_cases()
    for member in sorted(members):
        cases.append(("member " + member, "Agent",
                      {"name": member, "subagent_type": member}, "allow"))
    cases.append(("defer valid member", "DeferExecuteTool",
                  {"toolName": "Agent", "params": {
                      "name": "agent-engineer", "subagent_type": "agent-engineer"}}, "allow"))
    for label, tool, params, expected in cases:
        try:
            got = evaluate(tool, params, lead, members)["decision"]
            if got != expected:
                failures.append(label + ": expected " + expected + ", got " + got)
        except Exception as exc:
            failures.append(label + ": raised " + type(exc).__name__)
    malformed = [
        ("bad event", None),
        ("missing tool", {"tool_input": {}}),
        ("missing input", {"tool_name": "Read"}),
        ("bad input shape", {"tool_name": "Read", "tool_input": []}),
    ]
    for label, payload in malformed:
        if decide_payload(payload)["decision"] != "deny":
            failures.append(label + ": malformed input was not denied")
    return failures


def build_parser():
    parser = argparse.ArgumentParser(
        prog="lead_guard.py",
        description="Expert Studio lead PreToolUse closed-world guard (stdin JSON to hook JSON).")
    parser.add_argument("--self-test", action="store_true", help="run offline allow/deny regression tests")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.self_test:
        try:
            failures = self_test()
        except Exception as exc:
            print("[FAIL] lead_guard self-test: " + type(exc).__name__)
            return 1
        if failures:
            for failure in failures:
                print("[FAIL] " + failure)
            print("[FAIL] lead_guard self-test: %d failure(s)" % len(failures))
            return 1
        count = len(_self_test_cases()) + 6 + 1 + 4
        print("[OK] lead_guard self-test: %d cases passed" % count)
        return 0
    try:
        payload = json.load(sys.stdin)
        result = decide_payload(payload)
    except Exception:
        result = _deny("LG-INPUT: malformed JSON or unreadable event")
    try:
        json.dump(hook_output(result), sys.stdout, ensure_ascii=False, separators=(",", ":"))
        sys.stdout.write("\n")
        sys.stdout.flush()
    except Exception:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
