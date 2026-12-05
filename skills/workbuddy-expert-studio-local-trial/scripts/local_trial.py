#!/usr/bin/env python3
"""本地试用（先试后传）：把候选包落入临时沙箱，对沙箱副本跑三个校验脚本。

用法:
    python3 local_trial.py <包目录或.zip> [--keep] [--timeout N]

动作序列:
    1. 候选包（目录复制 / zip 解包）落入临时沙箱，源包只读、生产目录不写；
    2. 对沙箱副本依次跑 scripts/verify.py --release --zip <沙箱zip>、scripts/gates.py <沙箱包根>、
       scripts/dual_proof.py；
    3. 逐项打印 [OK]/[FAIL] 与退出码，末尾给汇总行；
    4. 退出码: 0 = 三脚本全 OK; 1 = 有未过项（含仅 WARN）; 2 = 用法或输入错误。

口径说明:
    - verify.py 一律显式传 --release --zip——放行口径要求 zip 结构判据必检，
      脚本内部先把沙箱副本打成根相对 zip 再传，因此 zip 判据不会缺失。
    - 仅 WARN 也算未过（放行口径是 exit 0），汇总行会区分 FAIL 与仅 WARN。
    - 沙箱内包目录名沿用候选包自身名字：包级判据含「顶层目录名 == plugin name」，
      固定改名会触发名称一致性假红——本地试用自己制造失败即失去意义。

零第三方依赖（仅标准库）；输出为纯文本 [OK]/[WARN]/[FAIL] 标记，无 emoji。
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

SCRIPTS = ("verify.py", "gates.py", "dual_proof.py")
TAIL_LINES = 3


def _tail(text: str, n: int = TAIL_LINES) -> str:
    """取输出末尾几行非空行，压成一行，便于一行式汇报。"""
    lines = [ln.strip() for ln in (text or "").strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:]) if lines else "无输出"


def _zip_parts(info: zipfile.ZipInfo) -> list:
    """Return safe relative parts, rejecting paths and non-file/dir entries."""
    name = info.filename
    if (not name or "\x00" in name or "\\" in name or name.startswith("/")
            or (len(name) >= 2 and name[1] == ":")):
        raise ValueError("非法 zip 条目路径: %r" % name)
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts[:-1]) or parts[-1] in (".", ".."):
        raise ValueError("zip 路径穿越或相对条目: %r" % name)
    raw_mode = (info.external_attr >> 16) & 0xFFFF
    if info.create_system == 3 and stat.S_IFMT(raw_mode):
        is_dir = stat.S_ISDIR(raw_mode)
        if not (is_dir or stat.S_ISREG(raw_mode)) or is_dir != info.is_dir():
            raise ValueError("zip 禁止符号链接或非普通文件/目录条目: %r" % name)
    return parts


def extract_zip(target: str, dst: str) -> None:
    """Safely extract a zip and restore each archived Unix file mode."""
    base = os.path.realpath(dst)
    with zipfile.ZipFile(target) as zf:
        entries = [(info, _zip_parts(info)) for info in zf.infolist()]
        for info, parts in entries:
            path = os.path.realpath(os.path.join(base, *parts))
            if os.path.commonpath((base, path)) != base:
                raise ValueError("zip 解包目标越界: %r" % info.filename)
        for info, parts in entries:
            path = os.path.join(base, *parts)
            if info.is_dir():
                os.makedirs(path, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.lexists(path):
                raise ValueError("zip 重复或冲突条目: %r" % info.filename)
            with zf.open(info, "r") as src, open(path, "xb") as out:
                shutil.copyfileobj(src, out)
            raw_mode = (info.external_attr >> 16) & 0xFFFF
            if info.create_system == 3:
                # Honor the archived mode (including 0600-only entries emitted
                # by some writers); do not widen permissions indiscriminately.
                os.chmod(path, stat.S_IMODE(raw_mode))
            else:
                os.chmod(path, 0o755 if path.endswith(".sh") else 0o644)


def materialize(target: str, sandbox: str) -> str:
    """把候选包落入沙箱，返回沙箱内的包根路径。

    目录候选必须**沿用其自身目录名**落进沙箱：包级判据含「顶层目录名 == plugin name」，
    若固定改名（如 pkg）会触发名称一致性假红——本地试用自己制造失败即失去意义。
    """
    if os.path.isdir(target):
        dst = os.path.join(sandbox, os.path.basename(os.path.normpath(target)))
        shutil.copytree(target, dst,
                        ignore=shutil.ignore_patterns("__pycache__", ".git", "*.pyc"))
        return dst
    if zipfile.is_zipfile(target):
        dst = os.path.join(sandbox, "pkg")
        os.makedirs(dst, exist_ok=True)
        extract_zip(target, dst)
        # zip 可能带唯一顶层目录：找到含 .codebuddy-plugin 或 scripts 的那层作为包根
        for name in sorted(os.listdir(dst)):
            sub = os.path.join(dst, name)
            if os.path.isdir(sub) and (os.path.exists(os.path.join(sub, ".codebuddy-plugin"))
                                       or os.path.exists(os.path.join(sub, "scripts"))):
                return sub
        return dst
    raise ValueError("目标既不是目录也不是 zip: %s" % target)


def make_zip(pkg_root: str, zip_path: str) -> None:
    """把沙箱包根打成根相对 zip（顶层前缀 = 包目录名），供 verify.py --zip 使用。"""
    parent = os.path.dirname(pkg_root)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(pkg_root):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
            for fn in sorted(files):
                fp = os.path.join(root, fn)
                zf.write(fp, os.path.relpath(fp, parent))


def run_one(name: str, argv: list, cwd: str, timeout: int):
    """跑一个校验脚本，返回 (name, ok, exit_code, detail)。"""
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return name, False, None, "运行超时（>%ds）" % timeout
    except Exception as exc:  # 解释器缺失等运行期异常
        return name, False, None, "运行异常: %s: %s" % (type(exc).__name__, exc)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        return name, True, 0, "exit=0"
    if r.returncode == 1 and "[WARN]" in out and "[FAIL]" not in out:
        return name, False, 1, "仅 WARN: " + _tail(out)
    return name, False, r.returncode, "exit=%s: %s" % (r.returncode, _tail(out))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="local_trial.py",
        description=("本地试用（先试后传）：候选包（目录或 zip）入临时沙箱，对沙箱副本跑 "
                     "verify.py / gates.py / dual_proof.py 三个校验脚本，打印 [OK]/[FAIL] "
                     "汇总并按结果给退出码。"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=("退出码：0 = 三脚本全 OK；1 = 有未过项（含仅 WARN）；2 = 用法或输入错误。"
                "示例：python3 local_trial.py <包目录或.zip> --keep"))
    ap.add_argument("target", help="候选包目录或 zip 文件路径")
    ap.add_argument("--keep", action="store_true", help="保留临时沙箱不清理，便于排查 FAIL 项")
    ap.add_argument("--timeout", type=int, default=300, help="单个校验脚本的超时秒数（默认 300）")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    target = os.path.abspath(args.target)
    if not os.path.exists(target):
        print("[FAIL] 输入错误: 目标不存在: %s" % target)
        return 2
    if args.timeout <= 0:
        print("[FAIL] 输入错误: --timeout 须为正整数（当前 %s）" % args.timeout)
        return 2

    sandbox = tempfile.mkdtemp(prefix="local_trial_")
    try:
        try:
            pkg_root = materialize(target, sandbox)
        except Exception as exc:
            print("[FAIL] 输入错误: 沙箱构建失败: %s: %s" % (type(exc).__name__, exc))
            return 2

        scripts_dir = os.path.join(pkg_root, "scripts")
        missing = [s for s in SCRIPTS if not os.path.isfile(os.path.join(scripts_dir, s))]
        results = []
        for s in missing:
            results.append((s, False, None, "脚本缺失: scripts/%s（包不完整，按 FAIL 计）" % s))

        if "verify.py" not in missing:
            zip_path = os.path.join(sandbox, "trial.zip")
            make_zip(pkg_root, zip_path)
            # 带 --release：沙箱试跑的定位就是「可作放行依据」，缺 zip 判据必须直接判红。
            # 脚本内部已把沙箱副本打成根相对 zip 再传，故 zip 判据不会缺失。
            results.append(run_one("verify.py",
                                   [sys.executable, os.path.join(scripts_dir, "verify.py"),
                                    "--release", "--zip", zip_path],
                                   pkg_root, args.timeout))
        if "gates.py" not in missing:
            results.append(run_one("gates.py",
                                   [sys.executable, os.path.join(scripts_dir, "gates.py"),
                                    pkg_root],
                                   pkg_root, args.timeout))
        if "dual_proof.py" not in missing:
            results.append(run_one("dual_proof.py",
                                   [sys.executable, os.path.join(scripts_dir, "dual_proof.py")],
                                   pkg_root, args.timeout))

        order = {name: i for i, name in enumerate(SCRIPTS)}
        results.sort(key=lambda item: order[item[0]])

        n_ok = 0
        for name, is_ok, code, detail in results:
            if is_ok:
                n_ok += 1
                print("[OK] %s %s" % (name, detail))
            else:
                tag = "仅 WARN" if detail.startswith("仅 WARN") else (
                    "超时" if code is None else "FAIL")
                print("[FAIL] %s %s（%s）" % (name, tag, detail))
        print("汇总: %d OK / %d 未过（共 %d 项）" % (n_ok, len(results) - n_ok, len(results)))
        print("沙箱: %s" % sandbox)
        return 0 if results and n_ok == len(results) else 1
    finally:
        if args.keep:
            print("--keep: 沙箱已保留，排查后请手动清理: %s" % sandbox)
        else:
            shutil.rmtree(sandbox, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
