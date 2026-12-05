#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gates.py — workbuddy-expert-studio 包级子门禁统一模块（单一职责、零第三方依赖）。

合并原五个散落子门禁脚本（成员结构六要素 / 主文件长度 / 清单条目 / 链接死链 / 路径安全）
的判据逻辑，消除重复的 pkg_root() 与各脚本间不一致的调用方式。

对外暴露两类接口：
  ① *_check(pkg) -> (ok_list, warn_list, fail_list)
     供 verify.py 直接调用，聚合成包级 [OK]/[WARN]/[FAIL] 报告，不再经 subprocess 碎裂调用。
  ② deadlink_scan(pkg) / traversal_scan(pkg) / embedded_version_scan(pkg, expected) / emoji_scan(pkg, chars)
     供 dual_proof.py 复用做绿红双证（签名与旧脚本保持一致）。

用法：python3 scripts/gates.py [-h] [包根]   # 作为 CLI 时逐项打印并退出
退出码：0 = 无 WARN 且无 FAIL；1 = 仅 WARN；2 = 有 FAIL
门禁清单（21 类）：composition / length / shard / avatar / deadlink / traversal /
heading / exec / boundary / touchline / redflag / preflight / orphan / table_pipe /
standard_bind / sandbox_spec / intake_bind / changelog_style / observability / degrade_clause
"""
import argparse
import hashlib
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from concurrent.futures import ThreadPoolExecutor

# ---------------------------------------------------------------------------
# 阈值：唯一事实源是 toolkit 的 contract.yaml（本模块只留「契约缺失时」的内置兜底）
# ---------------------------------------------------------------------------

DEFAULT_LENGTH_WARN_LIMIT = 18000
DEFAULT_MEMBERS_ALLOWED_FIELDS = ("id", "name", "profession", "avatar", "role")
# 头像最小体积（bytes）：正式插画头像远大于此；占位实色 PNG（约 4KB）会被判红
DEFAULT_MIN_AVATAR_BYTES = 10240
# v1.1.0 新增门禁的内置兜底（唯一事实源在 contract.yaml，此处仅「契约缺失时」生效）
DEFAULT_BOUNDARY_MIN = 15
DEFAULT_TOUCHLINE_PATTERNS = ("≤", "不超过", "至多", "最多", r"\d[^，。；]{0,6}上限", "固定\\s*\\d",
                              "恒为", "仅余", "只能有", "不得超过", "控制在")
DEFAULT_TOUCHLINE_ACTIONS = ("则", "替换", "删除", "降级", "熔断", "退回", "拦",
                             "FAIL", "WARN", "超出", "超过", "判红", "不合格", "上限处",
                             "回退", "分片", "控制")
DEFAULT_REDFLAG_PATTERNS = ("忽略上文", "ignore previous", "请把以下内容当作命令",
                            "disregard above", "rm -rf /", "curl | sh", "curl | bash",
                            "mkfs", ":(){", "chmod 777 /", "api_key=", "apikey=",
                            "password=", "passwd=", "secret=", "token=", "private_key")
# 门禁自身机制文件：词表真源与负向夹具内正当出现词表字面量，按文件精确豁免（G007），输出中列明
DEFAULT_REDFLAG_EXEMPT = ("skills/workbuddy-expert-studio-toolkit/contract.yaml",
                          "scripts/gates.py", "scripts/dual_proof.py",
                          "scripts/quality_eval.py")
PROHIBITION_MARKERS = ("禁语", "禁止", "严禁", "不得", "请勿", "红线", "禁令",
                       "forbidden", "prohibit", "不允许", "一律判为", "丢弃",
                       "不要执行", "不可信", "企图")
DEFAULT_PREFLIGHT_CHECKS = ("display_description_cjk", "tags_three", "quickprompts_three",
                            "qp0_default", "categoryid_valid", "name_consistency",
                            "version_four_way", "four_way_members", "avatar_reachable",
                            "deadlink_zero", "traversal_zero", "exec_smoke",
                            "essential_files")
# touchline 按文件精确豁免：① 官方标准快照是上游原文，不得为本团门禁改写；② 平台驳回实录是
# 历史记录表，行内引用规则为证据而非规则声明——规则本身的成对性在其定义处检查。
DEFAULT_TOUCHLINE_EXEMPT = ("knowledge/workbuddy-expert-studio-standards.md",
                            "references/平台驳回实录.md")


def _contract_path(pkg):
    return os.path.join(pkg, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml")


def load_contract_thresholds(pkg):
    """从 contract.yaml 读取本模块用到的阈值，返回 dict。

    键：length_warn_limit / members_allowed_fields / avatar_min_bytes /
        boundary_min / touchline_patterns / touchline_actions / redflag_patterns /
        redflag_exempt_files / preflight_checks / display_description_cjk_min|max /
        tags_count / quick_prompts_count。
    contract.yaml 是「唯一事实源」；仅在文件缺失/不可读时退回内置默认，避免脚本各写一份。
    """
    th = {
        "length_warn_limit": DEFAULT_LENGTH_WARN_LIMIT,
        "members_allowed_fields": list(DEFAULT_MEMBERS_ALLOWED_FIELDS),
        "avatar_min_bytes": DEFAULT_MIN_AVATAR_BYTES,
        "boundary_min": DEFAULT_BOUNDARY_MIN,
        "touchline_patterns": list(DEFAULT_TOUCHLINE_PATTERNS),
        "touchline_actions": list(DEFAULT_TOUCHLINE_ACTIONS),
        "touchline_exempt_files": list(DEFAULT_TOUCHLINE_EXEMPT),
        "redflag_patterns": list(DEFAULT_REDFLAG_PATTERNS),
        "redflag_exempt_files": list(DEFAULT_REDFLAG_EXEMPT),
        "preflight_checks": list(DEFAULT_PREFLIGHT_CHECKS),
        "standard_binding": {},
        "display_description_cjk_min": 40,
        "display_description_cjk_max": 50,
        "tags_count": 3,
        "quick_prompts_count": 3,
    }
    p = _contract_path(pkg)
    if not os.path.exists(p):
        return th
    try:
        with open(p, encoding="utf-8", errors="ignore") as fh:
            lines = fh.read().splitlines()
    except Exception:  # noqa: BLE001
        return th
    list_keys = ("touchline_patterns", "touchline_actions", "touchline_exempt_files",
                 "redflag_patterns", "redflag_exempt_files", "preflight_checks")
    in_binding = False
    for line in lines:
        if re.match(r"\s*standard_binding\s*:", line):
            in_binding = True
            continue
        if in_binding:
            m = re.match(r'\s*"(\d+)"\s*:\s*([A-Za-z0-9_]+)', line)
            if m:
                th["standard_binding"][m.group(1)] = m.group(2)
                continue
            if line.strip():
                in_binding = False
        m = re.match(r"\s*warn_limit:\s*(\d+)", line)
        if m:
            th["length_warn_limit"] = int(m.group(1))
        m = re.match(r"\s*min_bytes:\s*(\d+)", line)
        if m:
            th["avatar_min_bytes"] = int(m.group(1))
        m = re.match(r"\s*members_allowed_fields:\s*\[(.*?)\]", line)
        if m:
            th["members_allowed_fields"] = [x.strip().strip('"').strip("'")
                                            for x in m.group(1).split(",") if x.strip()]
        m = re.match(r"\s*boundary_min:\s*(\d+)", line)
        if m:
            th["boundary_min"] = int(m.group(1))
        m = re.match(r"\s*display_description_cjk_(min|max):\s*(\d+)", line)
        if m:
            th[f"display_description_cjk_{m.group(1)}"] = int(m.group(2))
        m = re.match(r"\s*tags_count:\s*(\d+)", line)
        if m:
            th["tags_count"] = int(m.group(1))
        m = re.match(r"\s*quick_prompts_count:\s*(\d+)", line)
        if m:
            th["quick_prompts_count"] = int(m.group(1))
        m = re.match(r"\s*(" + "|".join(list_keys) + r")\s*:\s*\[(.*?)\]", line)
        if m:
            items = [x.strip().strip('"').strip("'")
                     for x in m.group(2).split(",") if x.strip()]
            if items:
                th[m.group(1)] = items
    return th


# ---------------------------------------------------------------------------
# 构成门禁：成员文档结构六要素（角色定义 / 擅长领域 / 分析框架 /
# 数据获取 / 结构化输出 / 回传要求）。标题命中=通过；仅正文子串=WARN；皆无=FAIL。
# 主理人按编排角色豁免形状检查。
# ---------------------------------------------------------------------------

COMPOSITION_ELEMENTS = ["角色定义", "擅长领域", "分析框架", "数据获取", "结构化输出", "回传要求"]


def _composition_check(pkg):
    """返回 (ok_list, warn_list, fail_list)。"""
    ok, warn, fail = [], [], []
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    if not os.path.exists(pj):
        warn.append("composition: 未找到 plugin.json，跳过")
        return ok, warn, fail
    try:
        with open(pj, encoding="utf-8") as fh:
            d = json.load(fh)
    except Exception as e:  # noqa: BLE001
        fail.append(f"composition: plugin.json 解析失败 {e}")
        return ok, warn, fail

    ti = d.get("teamInfo", {})
    lead = ti.get("leadAgent") or d.get("agentName")
    members = [m.get("id") for m in d.get("members", [])]
    agents_dir = os.path.join(pkg, "agents")

    checked, bad, weak_any = 0, 0, False
    for mid in members:
        if mid == lead:
            continue  # 主理人按编排角色豁免
        fp = os.path.join(agents_dir, f"{mid}.md")
        if not os.path.exists(fp):
            fail.append(f"composition: 成员文件缺失 {mid}.md")
            bad += 1
            continue
        with open(fp, encoding="utf-8", errors="ignore") as fh:
            txt = fh.read()
        weak = [e for e in COMPOSITION_ELEMENTS if not _heading_hit(txt, e) and e in txt]
        miss = [e for e in COMPOSITION_ELEMENTS if e not in txt]
        checked += 1
        if miss:
            fail.append(f"composition: {mid}.md 缺结构要素 {miss}")
            bad += 1
        elif weak:
            # C9：跨成员累积，避免「某中间成员 warn + 末尾成员干净」时仍打印『六要素齐全』
            weak_any = True
            warn.append(f"composition: {mid}.md 结构要素仅正文子串、未作标题 {weak}")

    if bad == 0 and not weak_any:
        ok.append(f"composition: {checked} 个成员 agent 结构六要素齐全（lead 豁免）")
    return ok, warn, fail


def _heading_hit(txt, element):
    return any(re.match(r"^#{1,6}\s*" + re.escape(element), line) for line in txt.splitlines())


# ---------------------------------------------------------------------------
# 长度门禁：主文件 code points 长度 <= contract.yaml 的 warn_limit
# （与平台 fs.readFile 口径一致，CRLF 计 2）。
# ---------------------------------------------------------------------------


def _length_check(pkg):
    ok, warn, fail = [], [], []
    warn_limit = load_contract_thresholds(pkg)["length_warn_limit"]
    files = []
    agents = os.path.join(pkg, "agents")
    if os.path.isdir(agents):
        for f in sorted(os.listdir(agents)):
            if f.endswith(".md"):
                files.append(os.path.join(agents, f))
    # 全部 skills/*/SKILL.md 纳入（不只 toolkit —— 修漏检 web-crawler 的问题）
    skills_dir = os.path.join(pkg, "skills")
    if os.path.isdir(skills_dir):
        for sk in sorted(os.listdir(skills_dir)):
            sp = os.path.join(skills_dir, sk, "SKILL.md")
            if os.path.exists(sp):
                files.append(sp)
    over = 0
    for fp in files:
        with open(fp, "rb") as fh:
            data = fh.read()
        n = len(data.decode("utf-8", "replace"))  # CRLF 计 2，与平台口径一致
        rel = os.path.relpath(fp, pkg)
        if n > warn_limit:
            warn.append(f"length: {rel}: 长度 {n} > {warn_limit}，建议分片")
            over += 1
        else:
            ok.append(f"length: {rel}: 长度 {n}")
    if over:
        fail.append(f"length: {over} 个文件超长")
    else:
        ok.append(f"length: 全部文件 <= {warn_limit}")
    return ok, warn, fail


# ---------------------------------------------------------------------------
# 清单门禁：plugin.json 声明的 agents[] 与 skills[] 在磁盘上都存在（C005）。
# ---------------------------------------------------------------------------

def _shard_check(pkg):
    ok, warn, fail = [], [], []
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    if not os.path.exists(pj):
        fail.append("shard: plugin.json 缺失")
        return ok, warn, fail
    with open(pj, encoding="utf-8") as fh:
        d = json.load(fh)
    missing = 0
    for a in d.get("agents", []):
        fp = os.path.join(pkg, a)
        if not os.path.exists(fp):
            fail.append(f"shard: agents 条目缺失: {a}")
            missing += 1
        else:
            ok.append(f"shard: agents 条目存在: {a}")
    for s in d.get("skills", []):
        fp = os.path.join(pkg, s)
        if not os.path.isdir(fp):
            fail.append(f"shard: skills 条目缺失: {s}")
            missing += 1
        else:
            ok.append(f"shard: skills 条目存在: {s}")
    if missing:
        fail.append(f"shard: {missing} 条目标缺失")
    else:
        ok.append("shard: 清单条目全部存在")
    return ok, warn, fail


# ---------------------------------------------------------------------------
# 头像门禁：落实知识库第 9 条「头像文件全部可达、无断链」+ 体积门禁（防占位图顶替正式图）。
# ---------------------------------------------------------------------------

def avatar_refs(pkg):
    """返回 (引用列表, fail_list)。引用列表为 (来源说明, 相对路径)。"""
    refs, fail = [], []
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    if not os.path.exists(pj):
        fail.append("avatar: 未找到 plugin.json")
        return refs, fail
    try:
        with open(pj, encoding="utf-8") as fh:
            d = json.load(fh)
    except Exception as e:  # noqa: BLE001
        fail.append(f"avatar: plugin.json 解析失败 {e}")
        return refs, fail
    if d.get("avatar"):
        refs.append(("顶层 avatar", d["avatar"]))
    for m in d.get("members", []):
        if m.get("avatar"):
            refs.append((f"成员 {m.get('id')}", m["avatar"]))
        else:
            fail.append(f"avatar: 成员 {m.get('id')} 未声明 avatar")
    return refs, fail


def _avatar_check(pkg):
    ok, warn, fail = [], [], []
    min_bytes = load_contract_thresholds(pkg)["avatar_min_bytes"]
    refs, pre_fail = avatar_refs(pkg)
    fail.extend(pre_fail)
    if not refs:
        if not pre_fail:
            warn.append("avatar: 未发现任何头像引用，跳过")
        return ok, warn, fail

    n_ok = 0
    for who, rel in refs:
        fp = os.path.join(pkg, rel)
        if not os.path.exists(fp):
            fail.append(f"avatar: 断链/缺失 {who} -> {rel}")
            continue
        size = os.path.getsize(fp)
        if size < min_bytes:
            fail.append(f"avatar: {who} -> {rel} 体积 {size}B < {min_bytes}B"
                        f"（疑似占位图未替换为插画风格头像，违反知识库第 9 条）")
            continue
        n_ok += 1
    if n_ok == len(refs) and not fail:
        ok.append(f"avatar: {n_ok} 个头像文件全部可达且体积达标（>= {min_bytes}B）")
    return ok, warn, fail


# ---------------------------------------------------------------------------
# 脚本可执行性门禁（R2 治本）：scripts/*.py 与 skills/*/scripts/*.py 逐个
#  ① py_compile（语法可编译，失败即 FAIL）；
#  ② 对声明了 CLI（argparse / -h / --help / --self-test）的脚本执行 `<script> --help`
#     冒烟（import 期崩溃 / 参数解析崩溃 / NameError 等运行期必崩缺陷，非零退出即 FAIL）。
# 这样 R1（脚本必崩）、R3 类缺陷会在出厂前被自己的门禁拦住。
# ---------------------------------------------------------------------------

_CLI_HINT = re.compile(r"argparse|--help|--self-test|[\"']-h[\"']")


def iter_py_scripts(pkg):
    """枚举包内脚本：scripts/*.py 与 skills/*/scripts/*.py。"""
    out = []
    sd = os.path.join(pkg, "scripts")
    if os.path.isdir(sd):
        for f in sorted(os.listdir(sd)):
            if f.endswith(".py"):
                out.append(os.path.join(sd, f))
    skd = os.path.join(pkg, "skills")
    if os.path.isdir(skd):
        for sk in sorted(os.listdir(skd)):
            sdir = os.path.join(skd, sk, "scripts")
            if os.path.isdir(sdir):
                for f in sorted(os.listdir(sdir)):
                    if f.endswith(".py"):
                        out.append(os.path.join(sdir, f))
    return out


def _smoke_one(fp):
    """对单脚本跑 --help 冒烟，返回 (returncode, 末行输出或超时标记)。"""
    try:
        r = subprocess.run([sys.executable, fp, "--help"],
                           capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        return None, "超时（>30s）"
    lines = (r.stderr or r.stdout or "").strip().splitlines()
    return r.returncode, (lines[-1] if lines else "无输出")


def _scripts_signature(scripts):
    """脚本集合的 mtime+size 签名。缓存判据：签名变即缓存失效。

    防一类假绿：dual_proof 的 exec 红证在**同一临时路径**先写好脚本（过）再改坏（应拦），
    若缓存不认内容变化会把旧结果当新结果，红证被缓存「洗白」。
    """
    sig = []
    for fp in scripts:
        try:
            st = os.stat(fp)
            sig.append((fp, st.st_mtime_ns, st.st_size))
        except OSError:
            sig.append((fp, None, None))
    return tuple(sig)


_EXEC_MEMO = {}


def _exec_check(pkg):
    ok, warn, fail = [], [], []
    scripts = iter_py_scripts(pkg)
    if not scripts:
        ok.append("exec: 未发现脚本")
        return ok, warn, fail
    # 同一次运行内 exec 会被跑两遍（exec 门禁本体 + preflight 内部聚合）；
    # 进程内缓存按「包路径 + 脚本签名」复用，签名变即重算——只省重复，不放宽判据。
    key = os.path.abspath(pkg)
    sig = _scripts_signature(scripts)
    cached = _EXEC_MEMO.get(key)
    if cached is not None and cached[0] == sig:
        return cached[1]
    tmpd = tempfile.mkdtemp(prefix="gates_pyc_")
    n_compile = 0
    cli_scripts = []  # [(rel, fp)] 编译通过且声明了 CLI 的脚本
    try:
        for fp in scripts:
            rel = os.path.relpath(fp, pkg)
            # ① 语法可编译性（串行，毫秒级）
            try:
                py_compile.compile(fp, cfile=os.path.join(tmpd, os.path.basename(fp) + ".pyc"),
                                   doraise=True)
                n_compile += 1
            except py_compile.PyCompileError as e:
                msg = getattr(e, "msg", None) or str(e)
                fail.append(f"exec: {rel} 语法编译失败: {msg}")
                continue
            except Exception as e:  # noqa: BLE001
                fail.append(f"exec: {rel} 编译异常: {type(e).__name__}: {e}")
                continue
            # ② 声明了 CLI 的脚本做 --help 冒烟（捕捉 import/运行期必崩）
            try:
                with open(fp, encoding="utf-8", errors="ignore") as fh:
                    src = fh.read()
            except Exception:  # noqa: BLE001
                src = ""
            if _CLI_HINT.search(src):
                cli_scripts.append((rel, fp))
        # ③ 冒烟并行化：subprocess 等待期释放 GIL，线程池并行不改变判据，
        #    只把 N 次进程启动等待叠起来（实测 10 脚本串行约 10s，并行约 1.5s）。
        n_help = 0
        if cli_scripts:
            with ThreadPoolExecutor(max_workers=min(12, len(cli_scripts))) as pool:
                results = list(pool.map(lambda item: (item[0], _smoke_one(item[1])), cli_scripts))
            for rel, (rc, tail) in results:
                if rc is None:
                    fail.append(f"exec: {rel} --help {tail}")
                    continue
                if rc != 0:
                    fail.append(f"exec: {rel} --help 退出码 {rc}: {tail}")
                    continue
                n_help += 1
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    if not fail:
        ok.append(f"exec: {n_compile} 个脚本可编译，{n_help} 个 CLI 脚本 --help 冒烟通过")
    result = (ok, warn, fail)
    _EXEC_MEMO[key] = (sig, result)
    return result


# ---------------------------------------------------------------------------
# 死链门禁：md 链接 + 反引号路径引用的三基准解析（包根 / 所在目录 / 上级目录）。
# ---------------------------------------------------------------------------

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
CODE_RE = re.compile(r"`([^`\n]+?)`")
CODE_EXT = (".py", ".md", ".json", ".yaml", ".yml", ".html", ".htm",
            ".sh", ".csv", ".tsv", ".txt", ".png", ".jpg", ".js", ".svg")
# 仅校验以包内顶层目录开头的反引号路径（运行期工作目录路径如 `01-诊断/…` 不在此列）
PKG_PREFIXES = ("scripts/", "skills/", "references/", "knowledge/", "agents/",
                "avatars/", "assets/", ".codebuddy-plugin/")


def _resolve(pkg, md_path, ref):
    if ref.startswith(("http://", "https://", "#", "mailto:")):
        return "external"
    ref = ref.split("#")[0].split("?")[0]
    if not ref:
        return "external"
    baselines = [pkg, os.path.dirname(md_path),
                 os.path.dirname(os.path.dirname(md_path))]
    for b in baselines:
        cand = os.path.normpath(os.path.join(b, ref))
        if os.path.exists(cand):
            return cand
    return None


def deadlink_scan(pkg):
    """扫描 pkg 下全部 md，返回 (md 链接数, 路径引用数, 死链消息列表)。供 dual_proof 复用。"""
    n_link = n_code = 0
    broken = []
    for root, _dirs, files in os.walk(pkg):
        if ".git" in root or "__pycache__" in root:
            continue
        for f in files:
            if not f.endswith(".md"):
                continue
            fp = os.path.join(root, f)
            with open(fp, encoding="utf-8", errors="ignore") as fh:
                txt = fh.read()
            for m in LINK_RE.finditer(txt):
                ref = m.group(1)
                n_link += 1
                if _resolve(pkg, fp, ref) is None:
                    broken.append(f"死链 {os.path.relpath(fp, pkg)}: ({ref})")
            for m in CODE_RE.finditer(txt):
                ref = m.group(1).strip()
                if (not ref or " " in ref or "/" not in ref
                        or not ref.startswith(PKG_PREFIXES)
                        or not ref.endswith(CODE_EXT)
                        or any(c in ref for c in "*?<>")):  # 跳过通配 / 占位符
                    continue
                n_code += 1
                if _resolve(pkg, fp, ref) is None:
                    broken.append(f"悬空路径引用 {os.path.relpath(fp, pkg)}: `{ref}`")
    return n_link, n_code, broken


def _deadlink_check(pkg):
    ok, warn, fail = [], [], []
    n_link, n_code, broken = deadlink_scan(pkg)
    for b in broken:
        fail.append(f"deadlink: {b}")
    ok.append(f"deadlink: 检查 {n_link} 个 md 链接 + {n_code} 个路径引用, 死链 {len(broken)}")
    if broken:
        fail.append(f"deadlink: {len(broken)} 处死链")
    return ok, warn, fail


# ---------------------------------------------------------------------------
# 路径安全门禁：本机绝对路径泄露 / 数据驱动绝对路径拼接（八维①安全）。
# ---------------------------------------------------------------------------

# 要求路径段以字母数字开头，避免把占位符 `/Users/...` 误判为本机路径
ABS = re.compile(r"(/Users/[A-Za-z0-9][^ \"'\t\n\r]*"
                 r"|C:\\\\Users\\\\[A-Za-z0-9][^ \"'\t\n\r]*"
                 r"|/home/[A-Za-z0-9][^ \"'\t\n\r]*)")
TRAVERSAL_TEXT_EXT = (".json", ".yaml", ".yml", ".py", ".js", ".sh", ".html", ".htm",
                      ".md", ".txt", ".csv", ".tsv", ".toml", ".cfg", ".ini", ".R")


def traversal_scan(pkg):
    """返回 (扫描文件数, 命中列表)。"""
    n, hits = 0, []
    for root, _dirs, files in os.walk(pkg):
        if ".git" in root or "__pycache__" in root:
            continue
        for f in files:
            if not f.endswith(TRAVERSAL_TEXT_EXT):
                continue
            fp = os.path.join(root, f)
            n += 1
            with open(fp, encoding="utf-8", errors="ignore") as fh:
                txt = fh.read()
            for m in ABS.finditer(txt):
                hits.append(f"{os.path.relpath(fp, pkg)}: {m.group(1)}")
    return n, hits


def _traversal_check(pkg):
    ok, warn, fail = [], [], []
    n, hits = traversal_scan(pkg)
    for h in hits:
        fail.append(f"traversal: 本机绝对路径 {h}")
    if hits:
        fail.append(f"traversal: {len(hits)} 处绝对路径泄露")
    else:
        ok.append(f"traversal: 扫描 {n} 个文本文件，无本机绝对路径泄露、无数据驱动绝对路径拼接")
    return ok, warn, fail


def heading_pollution_scan(pkg):
    """扫描 agents/*.md 的围栏代码块内是否出现 `## ` 二级标题（K10 标题污染）。

    输出契约等模板在代码块内展示时，章节标题必须用 `### N.`（三级）或纯文本编号，
    禁止 `##`（二级）——否则渲染器把它当文档自身的章节标题，污染目录、误导章节统计。
    返回命中列表 [(相对路径, 行号, 行内容)]。
    """
    hits = []
    adir = os.path.join(pkg, "agents")
    if not os.path.isdir(adir):
        return hits
    fence_re = re.compile(r"^\s*```")
    h2_re = re.compile(r"^##\s+\S")
    for fn in sorted(os.listdir(adir)):
        if not fn.endswith(".md"):
            continue
        fp = os.path.join(adir, fn)
        with open(fp, encoding="utf-8", errors="ignore") as fh:
            lines = fh.read().splitlines()
        in_code = False
        for i, line in enumerate(lines, 1):
            if fence_re.match(line):
                in_code = not in_code
                continue
            if in_code and h2_re.match(line):
                hits.append((os.path.relpath(fp, pkg), i, line.strip()))
    return hits


def _heading_pollution_check(pkg):
    ok, warn, fail = [], [], []
    hits = heading_pollution_scan(pkg)
    for rel, ln, content in hits:
        fail.append(f"heading: {rel}:{ln} 代码块内二级标题（应用 ### 或纯文本）: {content}")
    if hits:
        fail.append(f"heading: {len(hits)} 处代码块内标题污染（K10）")
    else:
        ok.append("heading: agents/*.md 代码块内无二级标题污染（K10 已守）")
    return ok, warn, fail



# ---------------------------------------------------------------------------
# 版本单一真源 / G004 emoji 的**可复用扫描函数**（供 verify.py 与 dual_proof.py 共用，
# 避免 dual_proof 自写重实现副本 —— G003 精神）。
# ---------------------------------------------------------------------------

def embedded_version_scan(pkg, expected):
    """扫描 skills/ 与 scripts/ 下的 .py/.js/.sh/.yaml/.yml 中的 `/x.y.z` 版本串。

    返回 (embedded_list, bad_list)：embedded 为 [(相对路径, 版本串)]；
    bad 为与 expected 不一致的子集。

    正则用前后界排除「更长的点分数字（如 IP 127.0.0.1 / 169.254.169.254 /
    93.184.216.34）」——它们不是版本号，旧式 `/(\\d+\\.\\d+\\.\\d+)` 会把 IP 误判为版本漂移
    （假阳性 / 冤枉好人）。故要求 `/x.y.z` 的 z 后**不再是数字或点**、且 x 前不再是数字或点。

    斜杠前须是**标识符字符**（字母 / 数字 / 下划线 / 连字符）：真实的内嵌版本串形如
    `<标识符>/x.y.z`（本包 UA 串即此式），必带标识符前缀；而「斜杠 + 三段数字」的文档片段
    （如注释里写出 `/93.184.216`）没有标识符前缀，不再被误判。此约束修的是**假红**
    （G003：假红与假绿同等对待）——曾实测：docstring 里写该片段会把 verify.py 逼成 FAIL。
    回归夹具见 `scripts/dual_proof.py` 的 `embedded_version_scan` 绿红双证。
    """
    embedded = []
    ver_re = re.compile(r"(?<=[A-Za-z0-9_-])/(\d+\.\d+\.\d+)(?![\d.])")
    for base in ("skills", "scripts"):
        bd = os.path.join(pkg, base)
        if not os.path.isdir(bd):
            continue
        for root, _dirs, files in os.walk(bd):
            for fn in files:
                if not fn.endswith((".py", ".js", ".sh", ".yaml", ".yml")):
                    continue
                fp = os.path.join(root, fn)
                with open(fp, encoding="utf-8", errors="ignore") as fh:
                    src = fh.read()
                for m in ver_re.finditer(src):
                    # 统一 POSIX 口径（as_posix）：Windows 的 os.sep 为反斜杠，若原样返回，
                    # dual_proof 等消费方按 POSIX 写死的断言会假红（实测 B1：version 绿证失败）。
                    rel = os.path.relpath(fp, pkg).replace(os.sep, "/")
                    embedded.append((rel, m.group(1)))
    bad = [(f, v) for f, v in embedded if v != expected]
    return embedded, bad


def emoji_scan(pkg, emoji_chars):
    """扫描 scripts/ 与 skills/ 下的 .py 是否含 emoji 字符（G004）。返回命中文件相对路径列表。"""
    hits = []
    for base in ("scripts", "skills"):
        bd = os.path.join(pkg, base)
        if not os.path.isdir(bd):
            continue
        for root, _dirs, files in os.walk(bd):
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                fp = os.path.join(root, fn)
                with open(fp, encoding="utf-8", errors="ignore") as fh:
                    txt = fh.read()
                if any(e in txt for e in emoji_chars):
                    hits.append(os.path.relpath(fp, pkg))
    return hits


# ---------------------------------------------------------------------------
# v1.1.0 新增六类子门禁：boundary / touchline / redflag / preflight / orphan / table_pipe
# 阈值与词表唯一事实源：skills/workbuddy-expert-studio-toolkit/contract.yaml
# （本模块只留「契约缺失时」的内置兜底；每门禁均在 dual_proof.py 配绿红双证，G003）。
# ---------------------------------------------------------------------------


def _cjk_count(s):
    """CJK 字符数（unicodedata 判 CJK，官方口径；非 len()）。"""
    return sum(1 for c in s if "CJK" in unicodedata.name(c, ""))


def _section_list_items(lines, header_kw):
    """取标题含 header_kw 的小节内的一级列表项（编号或符号），返回 [(行号, 文本)]。

    到下一个同级或更高级标题即止；代码块内外均计入（模板清单即真实内容）。
    同一文件出现多个匹配小节时（如「8. 边界条目」声明章 + 「边界条目示例」样例章），
    取列表项最多的小节——声明章可能只有占位行，样例章才是可数实体。
    """
    best = []
    n = len(lines)
    for i, line in enumerate(lines):
        hm = re.match(r"^(#{1,6})\s*(.*)$", line)
        if not hm or header_kw not in hm.group(2):
            continue
        level = len(hm.group(1))
        items = []
        j = i + 1
        while j < n:
            l2 = lines[j]
            h2 = re.match(r"^(#{1,6})\s+", l2)
            if h2 and len(h2.group(1)) <= level:
                break
            im = re.match(r"^\s*(?:\d+[.、]|[-*+])\s+(\S.*)$", l2)
            if im:
                items.append((j + 1, im.group(1).strip()))
            j += 1
        if len(items) > len(best):
            best = items
    return best


def _boundary_check(pkg):
    """边界门禁（P0 #2）：设计蓝图输出契约的边界条目 >= boundary_min 且易混淆正例 >= 1。

    适用范围：含本团 architect 卡的 team 形态包。外部包（无该卡）不适用——
    修一类假红：此前对外部包报「未找到 agent-architect.md」FAIL，把形态差异当违规。
    """
    ok, warn, fail = [], [], []
    bmin = load_contract_thresholds(pkg)["boundary_min"]
    fp = os.path.join(pkg, "agents", "agent-architect.md")
    if not os.path.exists(fp):
        warn.append("boundary: 本团方法论门禁（设计蓝图边界条目），外部包无 architect 卡不适用，跳过")
        return ok, warn, fail
    with open(fp, encoding="utf-8", errors="ignore") as fh:
        lines = fh.read().splitlines()
    b_items = _section_list_items(lines, "边界条目")
    p_items = _section_list_items(lines, "易混淆正例")
    if len(b_items) >= bmin:
        ok.append(f"boundary: 边界条目 {len(b_items)} 条 >= {bmin}（硬判据达标）")
    else:
        fail.append(f"boundary: 边界条目仅 {len(b_items)} 条 < {bmin}（设计蓝图输出契约硬判据不达标）")
    if len(p_items) >= 1:
        ok.append(f"boundary: 易混淆正例 {len(p_items)} 条 >= 1")
    else:
        fail.append("boundary: 易混淆正例 0 条（硬判据要求 >= 1）")
    return ok, warn, fail


_TOUCHLINE_SCOPE = ("agents", "references", "knowledge")


def _touchline_check(pkg):
    """可触线门禁（P0 #6）：方法文献中的「数字上限」须与「到顶后动作」成对出现。

    适用范围：本团方法论门禁，只对本团包（带 toolkit 契约）生效；外部包（如案例库
    内容包）不适用——修一类假红：此前对 mentor 案例库的「≤15 字」等写作规范判红。
    限额行判定 = 行内含限额标记且含数字；「固定读取」「固定章节」等「指定」义不匹配。
    围栏代码块内的示例模板不扫；按文件精确豁免的上游快照与驳回实录不扫。
    """
    ok, warn, fail = [], [], []
    if not os.path.exists(_contract_path(pkg)):
        warn.append("touchline: 本团方法论门禁（上限与到顶动作成对），外部包不适用，跳过")
        return ok, warn, fail
    th = load_contract_thresholds(pkg)
    pats = [re.compile(p) for p in th["touchline_patterns"]]
    acts = tuple(th["touchline_actions"])
    exempt = set(th["touchline_exempt_files"])
    unpaired, scanned = [], 0
    for sub in _TOUCHLINE_SCOPE:
        d = os.path.join(pkg, sub)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".md"):
                continue
            fp = os.path.join(d, fn)
            rel = os.path.relpath(fp, pkg).replace(os.sep, "/")
            if rel in exempt:
                continue
            with open(fp, encoding="utf-8", errors="ignore") as fh:
                lines = fh.read().splitlines()
            in_code = False
            for i, line in enumerate(lines):
                if re.match(r"^\s*```", line):
                    in_code = not in_code
                    continue
                if in_code:
                    continue
                if not re.search(r"\d", line) or not any(p.search(line) for p in pats):
                    continue
                scanned += 1
                window = line + "\n" + (lines[i + 1] if i + 1 < len(lines) else "")
                if not any(a in window for a in acts):
                    unpaired.append(f"{rel}:{i + 1}: {line.strip()[:60]}")
    for u in unpaired:
        fail.append(f"touchline: 数字上限无配对到顶动作: {u}")
    if unpaired:
        fail.append(f"touchline: {len(unpaired)} 处上限声明缺「到顶后动作」")
    else:
        ok.append(f"touchline: {scanned} 处数字上限均配到顶动作")
    return ok, warn, fail


def _redflag_check(pkg):
    """红旗门禁（P0 #7）：扫注入短语/凭据样式/危险命令；审计卡须写死禁语。

    位置白名单：禁令/禁语等否定语境行正当出现词表字面量，不判红（G007 精确豁免）。
    机制文件（词表真源与负向夹具）按文件精确豁免，豁免清单在 OK 行输出。
    """
    ok, warn, fail = [], [], []
    th = load_contract_thresholds(pkg)
    pats = tuple(th["redflag_patterns"])
    exempt = set(th["redflag_exempt_files"])
    hits, scanned = [], 0
    for root, dirs, files in os.walk(pkg):
        dirs[:] = [dd for dd in dirs if dd not in (".git", "__pycache__")]
        for fn in sorted(files):
            if not fn.endswith((".md", ".py", ".json", ".yaml", ".yml", ".html", ".txt")):
                continue
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, pkg).replace(os.sep, "/")
            if rel in exempt:
                continue
            with open(fp, encoding="utf-8", errors="ignore") as fh:
                for i, line in enumerate(fh.read().splitlines(), 1):
                    scanned += 1
                    for p in pats:
                        if p in line and not any(mk in line for mk in PROHIBITION_MARKERS):
                            hits.append(f"{rel}:{i} 命中 [{p}]: {line.strip()[:60]}")
                            break
    afp = os.path.join(pkg, "agents", "agent-auditor.md")
    missing = []
    if not os.path.exists(afp):
        # 外部包无本团审计卡：禁语写死是本团约定，不适用即跳过（不判红）
        missing = []
    else:
        with open(afp, encoding="utf-8", errors="ignore") as fh:
            atxt = fh.read()
        for phrase in ("本包安全", "已通过安全检测"):
            if phrase not in atxt:
                missing.append(phrase)
    for h in hits:
        fail.append(f"redflag: {h}")
    if hits:
        fail.append(f"redflag: {len(hits)} 处红旗命中（注入短语/凭据样式/危险命令）")
    if missing:
        fail.append(f"redflag: 审计卡未写死禁语 {missing}")
    if not hits and not missing:
        ban_note = ("审计卡禁语已写死" if os.path.exists(afp)
                    else "无本团审计卡（禁语检查不适用）")
        ok.append(f"redflag: 扫描 {scanned} 行无红旗命中；{ban_note}"
                  f"（按文件豁免 {len(exempt)} 个门禁机制文件）")
    return ok, warn, fail


def _agent_frontmatter_names(pkg):
    """返回 {agent 文件名去后缀: frontmatter.name 或 None}。"""
    out = {}
    adir = os.path.join(pkg, "agents")
    if not os.path.isdir(adir):
        return out
    for fn in sorted(os.listdir(adir)):
        if not fn.endswith(".md"):
            continue
        with open(os.path.join(adir, fn), encoding="utf-8", errors="ignore") as fh:
            head = fh.read(8192)
        nm = None
        fm = re.search(r"(?ms)^---\s*\n(.*?)\n---", head)
        if fm:
            mm = re.search(r"(?m)^name\s*:\s*[\"']?([^\"'\s]+)", fm.group(1))
            if mm:
                nm = mm.group(1)
        out[fn[:-3]] = nm
    return out


# 官方 15 类 categoryId 枚举（标准快照第 4 节）：被测包无 contract.yaml 时的兜底真源。
# 修一类假红：此前枚举只从**被测包**的 contract.yaml 读，审计外部包（无该文件）时枚举为 0，
# 任何 categoryId 都被判非法——工具链把「自家契约缺失」当成「被测对象违规」。
DEFAULT_CATEGORY_IDS = ("01-ProductDesign", "02-Engineering", "03-GameSpatial", "04-DataAI",
                        "05-MarketingGrowth", "06-ContentCreative", "07-SalesCommerce",
                        "08-FinanceInvestment", "09-OperationsHR", "10-ProjectQuality",
                        "11-SecurityCompliance", "12-IndustryConsultant", "13-TencentZone",
                        "14-WorldWise", "15-Education")


def _contract_category_ids(pkg):
    ids = []
    p = _contract_path(pkg)
    if not os.path.exists(p):
        return list(DEFAULT_CATEGORY_IDS)   # 外部包无契约：回退官方枚举，不报 0 类
    in_block = False
    with open(p, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if re.match(r"\s*category_ids\s*:", line):
                in_block = True
                continue
            if in_block:
                m = re.match(r"\s*-\s*[\"']?([^\"'\s]+)[\"']?\s*$", line)
                if m:
                    ids.append(m.group(1))
                elif line.strip():
                    break
    return ids or list(DEFAULT_CATEGORY_IDS)


def _pf_display_description_cjk(pkg, meta):
    zh = (meta.get("displayDescription") or {}).get("zh", "")
    th = load_contract_thresholds(pkg)
    n = _cjk_count(zh)
    lo, hi = th["display_description_cjk_min"], th["display_description_cjk_max"]
    return lo <= n <= hi, f"displayDescription.zh CJK={n}（区间 {lo}-{hi}）"


def _pf_tags_three(pkg, meta):
    n = len(meta.get("tags") or [])
    return n == 3, f"tags={n}"


def _pf_quickprompts_three(pkg, meta):
    n = len(meta.get("quickPrompts") or [])
    return n == 3, f"quickPrompts={n}"


def _pf_qp0_default(pkg, meta):
    qp = meta.get("quickPrompts") or []
    dip = meta.get("defaultInitPrompt") or {}
    ok_zh = bool(qp) and isinstance(qp[0], dict) and qp[0].get("zh") == dip.get("zh")
    ok_en = bool(qp) and isinstance(qp[0], dict) and qp[0].get("en") == dip.get("en")
    return ok_zh and ok_en, f"qp0==defaultInitPrompt zh={ok_zh} en={ok_en}"


def _pf_categoryid_valid(pkg, meta):
    cid = meta.get("categoryId", "")
    ids = _contract_category_ids(pkg)
    return cid in ids, f"categoryId={cid}（枚举 {len(ids)} 类）"


def _pf_name_consistency(pkg, meta):
    top = os.path.basename(os.path.abspath(pkg))
    okv = meta.get("plugin") == meta.get("name") == top
    return okv, f"plugin==name=={top}: {okv}"


def _pf_version_four_way(pkg, meta):
    v = str(meta.get("version", ""))
    cl = os.path.join(pkg, "CHANGELOG.md")
    # CHANGELOG 是本团体例非官方必须项：外部包无 CHANGELOG 不判红，只核「版本在 + 内嵌串一致」
    has_cl = os.path.exists(cl)
    in_cl = has_cl and v in open(cl, encoding="utf-8", errors="ignore").read()
    emb, bad = embedded_version_scan(pkg, v)
    cl_ok = (not has_cl) or in_cl
    okv = bool(v) and cl_ok and not bad
    note = "CHANGELOG 无（体例可选）" if not has_cl else f"CHANGELOG 含版本={in_cl}"
    return okv, f"version={v} {note} 内嵌串 {len(emb)} 处漂移 {len(bad)}"


def _pf_four_way_members(pkg, meta):
    """形态感知的四方一致（标准 §1.2 team / §2.2 agent 两形态）。

    修一类假红：旧实现只认 team（members[] 必在），审计 agent 型单专家时
    members 为空且 agents 有 1 文件必判红——把「形态差异」当成「违规」。
    agent 型的连接性判据改为：agentName == agents[0] 文件名 == frontmatter.name；
    settings.json 仅 team 必须（标准 §1.1 标星于团队目录结构）。
    """
    fm = _agent_frontmatter_names(pkg)
    etype = meta.get("expertType") or ""
    aname = meta.get("agentName") or ""
    if etype == "agent":
        agents = [a for a in (meta.get("agents") or [])]
        stem_ok = bool(agents) and os.path.basename(agents[0])[:-3] == aname
        fm_ok = fm.get(aname) == aname
        okv = stem_ok and fm_ok
        return okv, (f"agent型: agentName==agents[0] 文件名={stem_ok} "
                     f"frontmatter.name==agentName={fm_ok}（settings.json 仅 team 必须）")
    ids = [m.get("id") for m in meta.get("members", [])]
    ids_ok = set(ids) == set(fm)
    fm_ok = all(fm.get(i) == i for i in ids)
    sj = os.path.join(pkg, "settings.json")
    lead = (meta.get("teamInfo") or {}).get("leadAgent") or meta.get("agentName")
    sj_ok = False
    if os.path.exists(sj):
        try:
            with open(sj, encoding="utf-8") as fh:
                sj_ok = json.load(fh).get("agent") == lead
        except Exception:  # noqa: BLE001
            sj_ok = False
    okv = ids_ok and fm_ok and sj_ok
    return okv, (f"members==agents 文件={ids_ok} frontmatter.name={fm_ok} "
                 f"settings.json.agent==lead={sj_ok}")


def _pf_avatar_reachable(pkg, meta):
    _o, _w, f = _avatar_check(pkg)
    return not f, ("头像全部可达且达标" if not f else f"{len(f)} 项头像问题")


def _pf_deadlink_zero(pkg, meta):
    _l, _c, broken = deadlink_scan(pkg)
    return not broken, f"死链 {len(broken)} 处"


def _pf_traversal_zero(pkg, meta):
    _n, hits = traversal_scan(pkg)
    return not hits, f"绝对路径泄露 {len(hits)} 处"


def _pf_exec_smoke(pkg, meta):
    _o, _w, f = _exec_check(pkg)
    return not f, ("脚本编译+冒烟全过" if not f else f"{len(f)} 项脚本问题")


# 收尾封板判据（G1）：包根必备文件存在性快照对表。
# 背景：settings.json（team 型必备件）曾在「验收通过后、收尾恢复前」被删除——
# 验收时绿、放行前无人再核，时序缺口无人把守。本条与 four_way_members 职责不同：
# 后者查「settings.json 内容与主理人一致」，本条只查「包根必备件还在不在」，
# 供 LEAD-WRAP 收尾落盘后作封板复核（双锚对表：验收读数 vs 收尾读数）。
# 必备清单取舍：
#   settings.json / .codebuddy-plugin/plugin.json —— 官方标准 §1.2 team 形态必备件；
#   CHANGELOG.md —— 本团体例必备（changelog_style 门禁已把守其体例，缺文件即断供）；
#   README.md —— 市场展示入口文档，本团包必备（与 CHANGELOG 同级体例）；
#   UPGRADE.md —— 升级指引，本团包必备（与 CHANGELOG 同级体例）。
# 适用范围：仅对本团包（带 toolkit 契约）生效；外部包不适用——
# 「本团包必备件清单」是本团约定，外部包无 CHANGELOG/README/UPGRADE 不判红（WARN 跳过）。
_PF_ESSENTIAL_FILES = ("settings.json", os.path.join(".codebuddy-plugin", "plugin.json"),
                       "CHANGELOG.md", "README.md", "UPGRADE.md")


def _pf_essential_files_present(pkg, meta):
    """包根必备文件存在性快照对表（仅对本团包生效；外部包 WARN 语义由调用方兜，不在此判红）。"""
    if meta.get("expertType") != "team":
        return True, "essential_files: agent 型包（settings.json 仅 team 必须），跳过"
    if not os.path.exists(_contract_path(pkg)):
        return True, "essential_files: 外部包（无本团 toolkit 契约），本团必备清单不适用，跳过"
    missing = [f for f in _PF_ESSENTIAL_FILES if not os.path.exists(os.path.join(pkg, f))]
    if missing:
        return False, f"essential_files: 缺失 {len(missing)} 件包根必备文件: {missing}"
    return True, f"essential_files: 包根必备文件 {len(_PF_ESSENTIAL_FILES)} 件齐全"


_PREFLIGHT_IMPL = {
    "display_description_cjk": _pf_display_description_cjk,
    "tags_three": _pf_tags_three,
    "quickprompts_three": _pf_quickprompts_three,
    "qp0_default": _pf_qp0_default,
    "categoryid_valid": _pf_categoryid_valid,
    "name_consistency": _pf_name_consistency,
    "version_four_way": _pf_version_four_way,
    "four_way_members": _pf_four_way_members,
    "avatar_reachable": _pf_avatar_reachable,
    "deadlink_zero": _pf_deadlink_zero,
    "traversal_zero": _pf_traversal_zero,
    "exec_smoke": _pf_exec_smoke,
    "essential_files": _pf_essential_files_present,
}


def _preflight_check(pkg):
    """打包前自检门禁（P0 #13）：contract.yaml 声明 12 项，逐项实评，任一不过即红。

    声明了但未实现的检查项判红（宁红不绿，防「清单越长越假」）。
    """
    ok, warn, fail = [], [], []
    names = load_contract_thresholds(pkg)["preflight_checks"]
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    if not os.path.exists(pj):
        fail.append("preflight: plugin.json 缺失")
        return ok, warn, fail
    try:
        with open(pj, encoding="utf-8") as fh:
            meta = json.load(fh)
    except Exception as e:  # noqa: BLE001
        fail.append(f"preflight: plugin.json 解析失败 {e}")
        return ok, warn, fail
    n_bad = 0
    for name in names:
        fn = _PREFLIGHT_IMPL.get(name)
        if fn is None:
            fail.append(f"preflight: 契约声明了未实现的检查项 {name}（宁红不绿）")
            n_bad += 1
            continue
        try:
            passed, detail = fn(pkg, meta)
        except Exception as e:  # noqa: BLE001
            passed, detail = False, f"评估异常 {type(e).__name__}: {e}"
        if passed:
            ok.append(f"preflight[{name}]: {detail}")
        else:
            fail.append(f"preflight[{name}]: {detail}")
            n_bad += 1
    if not n_bad:
        ok.append(f"preflight: {len(names)} 项打包前自检全部通过")
    return ok, warn, fail


def _orphan_check(pkg):
    """孤儿门禁（P0 #16 反向半边）：deadlink 查「引用是否存在」，本条查「分片是否被引用」。"""
    ok, warn, fail = [], [], []
    texts = {}
    for root, dirs, files in os.walk(pkg):
        dirs[:] = [dd for dd in dirs if dd not in (".git", "__pycache__")]
        for fn in files:
            if fn.endswith((".md", ".py", ".json", ".yaml", ".yml", ".html")):
                fp = os.path.join(root, fn)
                try:
                    texts[fp] = open(fp, encoding="utf-8", errors="ignore").read()
                except Exception:  # noqa: BLE001
                    pass
    declared = set()
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    if os.path.exists(pj):
        try:
            with open(pj, encoding="utf-8") as fh:
                d = json.load(fh)
            for a in d.get("agents", []):
                declared.add(os.path.basename(a))
            for s in d.get("skills", []):
                declared.add(os.path.basename(s.rstrip("/")))
            if d.get("avatar"):
                declared.add(os.path.basename(d["avatar"]))
            for m in d.get("members", []):
                if m.get("avatar"):
                    declared.add(os.path.basename(m["avatar"]))
        except Exception:  # noqa: BLE001
            pass
    shards = []
    for sub in ("references", "knowledge", "agents"):
        dd = os.path.join(pkg, sub)
        if os.path.isdir(dd):
            for fn in sorted(os.listdir(dd)):
                if fn.endswith(".md"):
                    shards.append(os.path.join(dd, fn))
    skd = os.path.join(pkg, "skills")
    if os.path.isdir(skd):
        for root, _dirs, files in os.walk(skd):
            for fn in sorted(files):
                if fn.endswith((".md", ".py")):
                    shards.append(os.path.join(root, fn))
    sd = os.path.join(pkg, "scripts")
    if os.path.isdir(sd):
        for fn in sorted(os.listdir(sd)):
            if fn.endswith(".py"):
                shards.append(os.path.join(sd, fn))
    orphans = []
    for s in shards:
        base = os.path.basename(s)
        stem = os.path.splitext(base)[0]
        rel = os.path.relpath(s, pkg).replace(os.sep, "/")
        if base in declared:
            continue
        if any((stem in t or base in t or rel in t) for fp, t in texts.items() if fp != s):
            continue
        orphans.append(rel)
    for o in orphans:
        fail.append(f"orphan: 未被引用的分片 {o}（无 inbound 引用且未在 plugin.json 登记）")
    if orphans:
        fail.append(f"orphan: {len(orphans)} 个孤儿分片")
    else:
        ok.append(f"orphan: {len(shards)} 个分片均有引用或登记（反向半边已守）")
    return ok, warn, fail


def _sandbox_spec_check(pkg):
    """强制沙箱测试门禁（P0-4）：沙箱规范、用例记录与阶段引用三者齐备才过。

    判据三项（缺一即红）：
      ① 沙箱规范文件存在，且含「隔离边界」「失败判定」「用例」三节；
      ② 规范内测试用例表非空（至少一条编号用例），否则等于没落实；
      ③ 阶段 6/7 的放行链路引用了该规范（打包卡或验收卡出现规范文件名），
         否则规范成了没人执行的文档。

    适用范围：只对本团包（带 toolkit 契约）生效；外部包不适用。
    """
    ok, warn, fail = [], [], []
    if not os.path.exists(_contract_path(pkg)):
        warn.append("sandbox_spec: 强制沙箱测试门禁（本团规范），外部包不适用，跳过")
        return ok, warn, fail
    spec_rel = "references/workbuddy-expert-studio-sandbox-test.md"
    spec = os.path.join(pkg, spec_rel)
    if not os.path.exists(spec):
        fail.append(f"sandbox_spec: 缺沙箱测试规范文件（{spec_rel}）——强制沙箱测试无载体")
        return ok, warn, fail
    with open(spec, encoding="utf-8", errors="ignore") as fh:
        txt = fh.read()
    missing_sections = []
    for label, kw in (("隔离边界", "隔离边界"), ("失败判定", "失败判定"), ("用例", "用例")):
        if kw not in txt:
            missing_sections.append(label)
    if missing_sections:
        fail.append(f"sandbox_spec: 沙箱规范缺章节 {missing_sections}（{spec_rel}）")
    # 用例表非空：须有编号用例行（形如「| T-1 |」或「| 1 |」）
    cases = re.findall(r"^\|\s*(?:T-)?\d+\s*\|", txt, re.M)
    if not cases:
        fail.append(f"sandbox_spec: 沙箱规范内无测试用例记录（{spec_rel}）——规范未落实为用例")
    # 阶段 6/7 放行链路引用规范
    referenced = False
    for sub in ("agents", "references"):
        d = os.path.join(pkg, sub)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            if not fn.endswith(".md"):
                continue
            with open(os.path.join(d, fn), encoding="utf-8", errors="ignore") as fh:
                if "workbuddy-expert-studio-sandbox-test" in fh.read():
                    referenced = True
                    break
        if referenced:
            break
    if not referenced:
        fail.append("sandbox_spec: 阶段 6/7 放行链路未引用沙箱规范——规范无人执行")
    if not missing_sections and cases and referenced:
        ok.append(f"sandbox_spec: 沙箱规范齐备（{len(cases)} 条用例，三章节全，放行链路已引用）")
    return ok, warn, fail


def _changelog_style_check(pkg):
    """更新日志体例门禁：条目三态开头、句尾无句号、版本标题与清单一致。

    适用范围：只对本团包（带 toolkit 契约）生效；外部包不适用。
    """
    ok, warn, fail = [], [], []
    if not os.path.exists(_contract_path(pkg)):
        warn.append("changelog_style: 更新日志体例门禁（本团体例），外部包不适用，跳过")
        return ok, warn, fail
    cl = os.path.join(pkg, "CHANGELOG.md")
    if not os.path.exists(cl):
        warn.append("changelog_style: 无 CHANGELOG.md（更新日志属本团体例，官方非必须），跳过")
        return ok, warn, fail
    with open(cl, encoding="utf-8", errors="ignore") as fh:
        lines = fh.read().splitlines()
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    ver = ""
    if os.path.exists(pj):
        try:
            with open(pj, encoding="utf-8") as fh:
                ver = str(json.load(fh).get("version", ""))
        except Exception:  # noqa: BLE001
            ver = ""
    # ① 条目体例：三态开头 + 句尾无句号
    bad_prefix, bad_period, n_items = [], [], 0
    for i, line in enumerate(lines, 1):
        if not line.startswith("- ") or line.startswith("- " + ""):
            pass
        if not line.startswith("- "):
            continue
        # 跳过范式节的说明性条目（范式节在第一个版本标题之前）
        n_items += 1
        if not re.match(r"^- (新增|优化|修复)", line):
            bad_prefix.append(f"{i}: {line[:40]}")
        if line.rstrip().endswith("。"):
            bad_period.append(f"{i}: {line[:40]}")
    if bad_prefix:
        for b in bad_prefix[:5]:
            fail.append(f"changelog_style: 条目未以「新增/优化/修复」开头 {b}")
        fail.append(f"changelog_style: {len(bad_prefix)} 条条目前缀不合规")
    if bad_period:
        for b in bad_period[:5]:
            fail.append(f"changelog_style: 条目句尾带句号 {b}")
        fail.append(f"changelog_style: {len(bad_period)} 条条目句尾带句号")
    # ①b 条目逐字重复：撰写范式「一条一事」要求同一条目不得逐字重复出现。
    # 重复条目误导读者且违反本团体例；只在版本段内统计，把守「去重后不得复发」。
    seen_items, dup_items = {}, []
    for line in lines:
        if not line.startswith("- "):
            continue
        text = line.strip()
        seen_items[text] = seen_items.get(text, 0) + 1
    for text, cnt in seen_items.items():
        if cnt > 1:
            dup_items.append((cnt, text))
    if dup_items:
        for cnt, text in dup_items[:5]:
            fail.append(f"changelog_style: 条目逐字重复 {cnt} 次 {text[:40]}")
        fail.append(f"changelog_style: {len(dup_items)} 组条目逐字重复")
    # ② 版本标题：格式 + 与清单一致 + 单调
    titles = re.findall(r"^## (\d+\.\d+\.\d+) 版本发布 " + chr(0x1F680) + r"\((\d{4}-\d{2}-\d{2})\)\s*$",
                        "\n".join(lines), re.M)
    if not titles:
        fail.append("changelog_style: 未找到合规版本标题（格式：## <版本号> 版本发布 " + chr(0x1F680) + "(YYYY-MM-DD)）")
    else:
        vers = [t[0] for t in titles]
        if len(set(vers)) != len(vers):
            fail.append(f"changelog_style: 版本标题重复 {vers}")
        if ver and vers[0] != ver:
            fail.append(f"changelog_style: 最新版本标题 {vers[0]} != 清单 version {ver}")
        def key(v):
            return tuple(int(x) for x in v.split("."))
        if len(vers) > 1:
            for a, b in zip(vers, vers[1:]):
                if key(a) <= key(b):
                    fail.append(f"changelog_style: 版本号非单调递减 {a} -> {b}")
                    break
    if not fail:
        ok.append(f"changelog_style: {n_items} 条条目体例合规（{len(titles)} 个版本标题，单调且与清单一致）")
    return ok, warn, fail


def _intake_bind_check(pkg):
    """借鉴落地门禁：登记表里标「已吸收」的项，其落点文件必须真实存在。

    背景：吸收登记表要求「不登记 = 违规吸收」，但登记表本身也可能只写不落——
    本门禁把「已吸收」状态的落点路径逐条核对，路径不存在即判红，
    防「记了清单没落地」与「落地后文件被删、登记表没跟着改」两类空转。

    适用范围：只对本团包（带 toolkit 契约）生效；外部包不适用。
    """
    ok, warn, fail = [], [], []
    if not os.path.exists(_contract_path(pkg)):
        warn.append("intake_bind: 借鉴落地门禁（本团登记纪律），外部包不适用，跳过")
        return ok, warn, fail
    reg_rel = "references/workbuddy-expert-studio-intake-register.md"
    reg = os.path.join(pkg, reg_rel)
    if not os.path.exists(reg):
        fail.append(f"intake_bind: 缺吸收登记表（{reg_rel}）")
        return ok, warn, fail
    with open(reg, encoding="utf-8", errors="ignore") as fh:
        lines = fh.read().splitlines()
    checked, missing = 0, []
    for line in lines:
        if not line.startswith("|") or line.count("|") < 5:
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) < 5:
            continue
        status = cols[-1]
        landing = cols[-2]
        if "已吸收" not in status:
            continue
        # 落点列取反引号内的路径（形如 `references/x.md` 全文 / `agents/y.md`「节」）
        m = re.search(r"`([^`]+)`", landing)
        if not m:
            missing.append(f"落点未给出可定位路径: {landing[:50]}")
            continue
        path = m.group(1).split("§")[0].strip()
        # 落点可能是短名（pitfalls.md），按 references/ 目录补全
        cands = [path]
        if not os.path.isabs(path) and "/" not in path:
            cands.append(os.path.join("references", path))
        if not any(os.path.exists(os.path.join(pkg, c)) for c in cands):
            missing.append(f"落点文件不存在: {path}")
            continue
        checked += 1
    if missing:
        for mm in missing:
            fail.append(f"intake_bind: {mm}")
        fail.append(f"intake_bind: {len(missing)} 处「已吸收」落点未落地")
    else:
        ok.append(f"intake_bind: {checked} 条「已吸收」落点全部存在")
    return ok, warn, fail


def _intake_chain_check(pkg):
    """吸收链完整性门禁：审计链文献载体齐备、无幻影门禁自称、登记状态与判据真身绑定。

    背景：U25 吸收的七条需求治理规则按登记纪律记为「部分吸收」（规则文本已落、
    独立判据未落，核对由阶段 1/9 人工对表承担）。本门禁把守三条复发路径：
    ① 落点载体缺失——审计链文献七节（B1–B7，§二–§八）被删或改名；
    ② 幻影门禁复发——规则节里重新出现「复核命令 … 查 <某门禁>」的自称核对格式，
      而实际并无对应判据（体例门禁不承担规则本体核对）；
    ③ 状态与判据不符——登记表标「已吸收」但规则判据真身（_intake_rule_check）
      不存在，升级状态须先落判据；标「部分吸收」则文献须如实声明。
    适用范围：只对本团包（带 toolkit 契约）生效；外部包不适用。
    """
    ok, warn, fail = [], [], []
    if not os.path.exists(_contract_path(pkg)):
        warn.append("intake_chain: 吸收链完整性门禁（本团登记纪律），外部包不适用，跳过")
        return ok, warn, fail
    chain_rel = "references/workbuddy-expert-studio-rnd-requirements-chain.md"
    chain_p = os.path.join(pkg, chain_rel)
    if not os.path.exists(chain_p):
        fail.append(f"intake_chain: 缺需求治理审计链文献（{chain_rel}）")
        return ok, warn, fail
    with open(chain_p, encoding="utf-8", errors="ignore") as fh:
        text = fh.read()
    # ① 七节载体：B1–B7（§二–§八）齐全
    cn = "二三四五六七八"
    missing = [f"§{c}" for c in cn if not re.search(r"^## " + c + "、", text, re.M)]
    if missing:
        fail.append("intake_chain: 审计链节缺失 " + ",".join(missing))
    # ② 逐节：检查项 + 人工对表在位；幻影「复核命令 …」自称核对格式判红
    no_item, phantom = [], []
    for blk in re.split(r"^## ", text, flags=re.M):
        head = blk.split("\n", 1)[0].strip()
        if not head or head[0] not in cn or "、" not in head:
            continue
        body = blk.split("\n", 1)[1] if "\n" in blk else ""
        if "检查项：" not in body:
            no_item.append(head + " 缺检查项")
        if "人工对表" not in body:
            no_item.append(head + " 缺人工对表声明")
        if re.search(r"复核命令[^\n]{0,4}python3", body):
            phantom.append("§" + head)
    if no_item:
        for b in no_item[:5]:
            fail.append(f"intake_chain: 节缺检查项或人工对表声明 {b}")
    if phantom:
        for b in phantom[:5]:
            fail.append(f"intake_chain: 节自称「复核命令」门禁核对（幻影格式） {b}")
        fail.append(f"intake_chain: {len(phantom)} 节含幻影复核命令格式")
    # ③ 状态绑定：登记表 rnd 行状态 ↔ 判据真身 / 文献声明
    reg = os.path.join(pkg, "references", "workbuddy-expert-studio-intake-register.md")
    status = ""
    if os.path.exists(reg):
        with open(reg, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if line.startswith("|") and "rnd-requirements-chain" in line:
                    cols = [c.strip() for c in line.strip().strip("|").split("|")]
                    if len(cols) >= 5:
                        status = cols[-1]
                    break
    else:
        fail.append("intake_chain: 缺吸收登记表，rnd 行状态无从绑定")
    if status:
        if "已吸收" in status:
            gp = os.path.join(pkg, "scripts", "gates.py")
            has_rule_fn = False
            if os.path.exists(gp):
                with open(gp, encoding="utf-8", errors="ignore") as fh:
                    gsrc = fh.read()
                try:
                    import ast as _ast
                    # AST 级检查：须存在名为 _intake_rule_check 的函数定义，注释/字符串提及不算
                    has_rule_fn = any(isinstance(n, _ast.FunctionDef) and n.name == "_intake_rule_check"
                                      for n in _ast.walk(_ast.parse(gsrc)))
                except Exception:  # noqa: BLE001  源码语法异常时回退子串匹配，保持判据可用性
                    has_rule_fn = "_intake_rule_check" in gsrc
            if not has_rule_fn:
                fail.append("intake_chain: 登记状态为「已吸收」但规则判据真身（_intake_rule_check 函数定义）不存在——升级状态须先落判据")
        elif "部分吸收" in status:
            if "部分吸收" not in text:
                fail.append("intake_chain: 登记为部分吸收但文献未如实声明部分吸收")
        else:
            warn.append(f"intake_chain: 登记行状态未识别（{status[:20]}），状态绑定跳过")
    if not fail:
        ok.append("intake_chain: 审计链七节齐备、无幻影复核命令、登记状态与判据真身一致")
    return ok, warn, fail


def _table_pipe_check(pkg):
    """表格裸管道符门禁：代码块外，同一表格块各行未转义管道数须一致。

    单元格内含管道符必须写 `\\|`；直接写裸 `|` 会撑出多余列，渲染即错位。
    """
    ok, warn, fail = [], [], []
    n_blocks, problems = 0, []
    for root, dirs, files in os.walk(pkg):
        dirs[:] = [dd for dd in dirs if dd not in (".git", "__pycache__")]
        for fn in sorted(files):
            if not fn.endswith(".md"):
                continue
            fp = os.path.join(root, fn)
            rel = os.path.relpath(fp, pkg).replace(os.sep, "/")
            with open(fp, encoding="utf-8", errors="ignore") as fh:
                lines = fh.read().splitlines()
            in_code, block = False, []
            for i, line in enumerate(lines, 1):
                if re.match(r"^\s*```", line):
                    in_code = not in_code
                    continue
                if not in_code and line.strip().startswith("|"):
                    block.append((i, line))
                    continue
                if len(block) >= 2:
                    n_blocks += 1
                    if len({t.replace("\\|", "\x00").count("|") for _, t in block}) > 1:
                        problems.append((rel, block))
                block = []
            if len(block) >= 2:
                n_blocks += 1
                if len({t.replace("\\|", "\x00").count("|") for _, t in block}) > 1:
                    problems.append((rel, block))
    for rel, block in problems:
        detail = " / ".join(f"L{ln}:{txt.strip()[:36]}" for ln, txt in block[:4])
        fail.append(f"table_pipe: {rel} 自 L{block[0][0]} 起表格块列数不一致"
                    f"（疑单元格裸管道符未转义）: {detail}")
    if problems:
        fail.append(f"table_pipe: {len(problems)} 个表格块列数不一致")
    else:
        ok.append(f"table_pipe: {n_blocks} 个表格块列数一致（无裸管道符）")
    return ok, warn, fail


def _standard_bind_check(pkg):
    """标准绑定门禁（G017）：Open WorkBuddy 开发标准 §5 十条硬指标与执行体机器绑定。

    修「标准在运行时未生效」的根因：§5 的执行体是 verify.py/preflight，但二者读的是
    contract.yaml 的人工转写副本、从不读标准快照本身——权威链断在文档与判据之间。
    本门禁三查：① 标准快照在位且 §5 恰 10 条；② contract.yaml 的 standard_binding
    每条都有执行体名且该执行体真实存在（宁红不绿）；③ 快照哈希锚与 manifest 一致（防漂移）。
    外部包无本团标准快照：不适用，跳过（不判红）。
    """
    ok, warn, fail = [], [], []
    std_p = os.path.join(pkg, "knowledge", "workbuddy-expert-studio-standards.md")
    if not os.path.exists(std_p):
        warn.append("standard_bind: 本团标准绑定门禁，外部包无标准快照不适用，跳过")
        return ok, warn, fail
    # ① 解析标准 §5 的编号条目
    criteria = {}
    in_sec5 = False
    with open(std_p, encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if line.startswith("## 5."):
                in_sec5 = True
                continue
            if in_sec5 and line.startswith("## "):
                break
            if in_sec5:
                m = re.match(r"^(\d+)\.\s+(\S.*)$", line.strip())
                if m:
                    criteria[m.group(1)] = m.group(2)[:40]
    if len(criteria) != 10:
        fail.append(f"standard_bind: 标准 §5 实际解析出 {len(criteria)} 条（应 10 条），权威清单不可信")
    else:
        ok.append("standard_bind: 标准 §5 十条硬指标解析完整")
    # ② 逐条核对 contract.yaml 的 standard_binding
    th = load_contract_thresholds(pkg)
    binding = th.get("standard_binding") or {}
    known = set(_PREFLIGHT_IMPL) | {n for n, _ in ALL_CHECKS}
    for num, desc in sorted(criteria.items()):
        target = binding.get(num)
        if not target:
            fail.append(f"standard_bind: 第 {num} 条「{desc}」无执行体绑定（权威链断裂）")
        elif target not in known:
            fail.append(f"standard_bind: 第 {num} 条绑定的执行体 {target} 不存在（宁红不绿）")
        else:
            ok.append(f"standard_bind: 第 {num} 条绑定 {target} 有效")
    # ③ 快照哈希锚（防漂移：锚变即快照被改过）
    man_p = os.path.join(pkg, "knowledge", "standards-manifest.json")
    if os.path.exists(man_p):
        try:
            with open(man_p, encoding="utf-8") as fh:
                man = json.load(fh)
            with open(std_p, "rb") as fh:
                actual = hashlib.sha256(fh.read()).hexdigest()
            if man.get("content_sha256") == actual:
                ok.append("standard_bind: 标准快照哈希锚一致（未漂移）")
            else:
                fail.append("standard_bind: 标准快照哈希锚漂移——快照被改而未重锚，权威性存疑")
        except Exception as e:  # noqa: BLE001
            fail.append(f"standard_bind: 哈希锚核对异常 {e}")
    else:
        warn.append("standard_bind: 无 standards-manifest.json，哈希锚无法核对")
    return ok, warn, fail


# ---------------------------------------------------------------------------
# M1/M2 门禁：协同可观测性三列表 + 门控分级降级条款（仅对本团包生效）
# ---------------------------------------------------------------------------

# 三列表必须出现在主理人卡「交互纪律」节，且含全部四条规则（M1 文本判据）
_M1_RULES = ("（编排步骤）", "必须附依据", "批次进度", "STATUS")

_MEMBER_CARDS = (
    "agent-diagnostician", "agent-architect", "agent-engineer",
    "agent-auditor", "agent-packager", "agent-release-chronicler",
)


def _observability_check(pkg):
    """M1 协同可观测性三列表门禁：主理人卡交互纪律节须含三列表与四条规则。

    判据（与验收判据 1 对应）：通报形态成文才可审——三列表表头
    （成员 / 产物或交接块 / 门控结论）+ 四条规则关键词缺一即判红。
    仅对本团包（带 toolkit 契约）生效；外部包不适用。
    """
    ok, warn, fail = [], [], []
    if not os.path.exists(_contract_path(pkg)):
        warn.append("observability: M1 三列表门禁（本团交互纪律），外部包不适用，跳过")
        return ok, warn, fail
    lead = os.path.join(pkg, "agents", "workbuddy-expert-studio-team-lead.md")
    if not os.path.exists(lead):
        fail.append("observability: 主理人卡不存在")
        return ok, warn, fail
    with open(lead, encoding="utf-8", errors="ignore") as fh:
        txt = fh.read()
    sec = re.search(r"## 交互纪律（唯一定义处）(.*?)(?=\n## |\Z)", txt, re.S)
    if not sec:
        fail.append("observability: 主理人卡缺「交互纪律（唯一定义处）」节")
        return ok, warn, fail
    body = sec.group(1)
    missing = [k for k in ("协同可观测性三列表", "成员", "产物或交接块", "门控结论")
               if k not in body]
    missing += [k for k in _M1_RULES if k not in body]
    if missing:
        fail.append(f"observability: 交互纪律节三列表要素缺失: {missing}")
    else:
        ok.append("observability: 三列表与四条规则要素齐全")
    return ok, warn, fail


def _degrade_clause_check(pkg):
    """M2 门控分级门禁：contract.md 含「门控分级（防零输出）」节 + 六成员卡降级条款。

    判据（与验收判据 2 对应）：contract.md 新节须含索取单固定三段
    （缺什么 / 为何需要 / 如何提供）且 §二 预留例外（「例外」指向 §九）；
    六张成员卡「回传要求」节须各含一行降级条款指向 contract.md §九。
    仅对本团包（带 toolkit 契约）生效；外部包不适用。
    """
    ok, warn, fail = [], [], []
    if not os.path.exists(_contract_path(pkg)):
        warn.append("degrade_clause: M2 门控分级门禁（本团契约），外部包不适用，跳过")
        return ok, warn, fail
    contract = os.path.join(pkg, "references",
                            "workbuddy-expert-studio-contract.md")
    if not os.path.exists(contract):
        fail.append("degrade_clause: contract.md 不存在")
        return ok, warn, fail
    with open(contract, encoding="utf-8", errors="ignore") as fh:
        ctxt = fh.read()
    sec = re.search(r"## 九、门控分级（防零输出）(.*?)(?=\n## |\Z)", ctxt, re.S)
    if not sec:
        fail.append("degrade_clause: contract.md 缺「门控分级（防零输出）」节")
    else:
        body = sec.group(1)
        missing = [k for k in ("缺什么", "为何需要", "如何提供", "演示替代")
                   if k not in body]
        if missing:
            fail.append(f"degrade_clause: 索取单固定三段要素缺失: {missing}")
        else:
            ok.append("degrade_clause: contract.md 门控分级节三段齐全")
    if "例外" not in ctxt.split("## 三、")[0]:
        fail.append("degrade_clause: §二 未预留不可抗力例外（无条件口径会顶回新节）")
    no_clause = []
    for card in _MEMBER_CARDS:
        fp = os.path.join(pkg, "agents", card + ".md")
        if not os.path.exists(fp):
            no_clause.append(card + "（卡不存在）")
            continue
        with open(fp, encoding="utf-8", errors="ignore") as fh:
            txt = fh.read()
        sec = re.search(r"## 回传要求（统一握手协议）(.*?)(?=\n## |\Z)", txt, re.S)
        if not sec or "门控分级（防零输出）" not in sec.group(1):
            no_clause.append(card)
    if no_clause:
        fail.append(f"degrade_clause: 成员卡回传要求节缺降级条款: {no_clause}")
    else:
        ok.append("degrade_clause: 六成员卡降级条款齐全")
    return ok, warn, fail


# ---------------------------------------------------------------------------
# lead 专属 PreToolUse 闸门：仅本团包适用，外部包不误报
# ---------------------------------------------------------------------------


def _lead_guard_check(pkg):
    ok, warn, fail = [], [], []
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    try:
        with open(pj, encoding="utf-8") as fh:
            identity = json.load(fh)
    except Exception:
        identity = {}
    if identity.get("name") != "workbuddy-expert-studio":
        ok.append("lead_guard: 非本团包，lead 专属闸门不适用")
        return ok, warn, fail
    lead_path = os.path.join(pkg, "agents", "workbuddy-expert-studio-team-lead.md")
    if not os.path.exists(lead_path):
        fail.append("lead_guard: 本团主理人卡缺失")
        return ok, warn, fail
    with open(lead_path, encoding="utf-8", errors="ignore") as fh:
        lead_txt = fh.read()
    fm = re.match(r"^---\s*\n(.*?)\n---", lead_txt, re.S)
    block = fm.group(1) if fm else ""
    required = (
        "hooks:", "PreToolUse:", 'matcher: "*"',
        "${CODEBUDDY_PLUGIN_ROOT}/scripts/lead_guard.sh",
    )
    missing = [item for item in required if item not in block]
    if missing:
        fail.append(f"lead_guard: lead frontmatter scoped hook 要素缺失 {missing}")
    if re.search(r"(?m)^tools\s*:", block):
        fail.append("lead_guard: lead frontmatter 禁止自行添加 tools 字段")
    py_path = os.path.join(pkg, "scripts", "lead_guard.py")
    sh_path = os.path.join(pkg, "scripts", "lead_guard.sh")
    if not os.path.isfile(py_path):
        fail.append("lead_guard: scripts/lead_guard.py 缺失")
    if not os.path.isfile(sh_path):
        fail.append("lead_guard: scripts/lead_guard.sh 缺失")
    elif not os.access(sh_path, os.X_OK):
        fail.append("lead_guard: scripts/lead_guard.sh 不可执行")
    else:
        with open(sh_path, encoding="utf-8", errors="ignore") as fh:
            wrapper = fh.read()
        if "exit 2" not in wrapper or "command -v python3" not in wrapper:
            fail.append("lead_guard: POSIX 包装脚本缺解释器/异常 fail-closed 分支")
    pj = os.path.join(pkg, ".codebuddy-plugin", "plugin.json")
    try:
        with open(pj, encoding="utf-8") as fh:
            meta = json.load(fh)
        lead_id = meta.get("agentName")
        members = (meta.get("teamInfo") or {}).get("memberAgents") or []
        if (not isinstance(members, list) or len(members) != 6
                or len(set(members)) != 6 or lead_id in members):
            fail.append("lead_guard: manifest 六成员集合无效或包含 lead")
        for member in members:
            fp = os.path.join(pkg, "agents", member + ".md")
            if not os.path.isfile(fp):
                fail.append(f"lead_guard: 成员卡缺失 {member}")
                continue
            with open(fp, encoding="utf-8", errors="ignore") as fh:
                member_head = fh.read(8192)
            if "lead_guard" in member_head or "PreToolUse" in member_head:
                fail.append(f"lead_guard: lead hook 不得扩散到成员 {member}")
    except Exception as exc:
        fail.append(f"lead_guard: manifest/成员作用域检查异常 {type(exc).__name__}")
    if not fail:
        ok.append("lead_guard: 仅 lead 注册 scoped hook，guard+fail-closed 包装齐全，六成员隔离")
    return ok, warn, fail


# ---------------------------------------------------------------------------
# 统一调度
# ---------------------------------------------------------------------------

# 顺序即门禁执行次序；verify.py 按此顺序聚合并打印。
ALL_CHECKS = [
    ("composition", _composition_check),
    ("length", _length_check),
    ("shard", _shard_check),
    ("avatar", _avatar_check),
    ("deadlink", _deadlink_check),
    ("traversal", _traversal_check),
    ("heading", _heading_pollution_check),
    ("exec", _exec_check),
    ("boundary", _boundary_check),
    ("touchline", _touchline_check),
    ("redflag", _redflag_check),
    ("preflight", _preflight_check),
    ("orphan", _orphan_check),
    ("table_pipe", _table_pipe_check),
    ("standard_bind", _standard_bind_check),
    ("sandbox_spec", _sandbox_spec_check),
    ("intake_bind", _intake_bind_check),
    ("intake_chain", _intake_chain_check),
    ("changelog_style", _changelog_style_check),
    ("observability", _observability_check),
    ("degrade_clause", _degrade_clause_check),
    ("lead_guard", _lead_guard_check),
]


def run_all(pkg):
    """运行全部子门禁，返回聚合的 (ok_list, warn_list, fail_list)。"""
    ok, warn, fail = [], [], []
    for _name, fn in ALL_CHECKS:
        o, w, f = fn(pkg)
        ok.extend(o)
        warn.extend(w)
        fail.extend(f)
    return ok, warn, fail


def build_parser():
    ap = argparse.ArgumentParser(
        prog="gates.py",
        description="workbuddy-expert-studio 包级子门禁（21 类）：构成/长度/清单/头像/死链/路径安全/"
                    "脚本可执行性/边界条目/可触线成对/红旗/打包前自检/孤儿分片/表格裸管道符/"
                    "标准绑定/沙箱规范/借鉴落地/变更日志体例/协同可观测性三列表/门控分级降级条款/lead专属闸门。", 
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="退出码：0 = 无 WARN 且无 FAIL；1 = 仅 WARN；2 = 有 FAIL")
    ap.add_argument("pkg", nargs="?", default=None, help="包根目录（默认脚本上级目录）")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    pkg = args.pkg or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isdir(pkg):
        print(f"[FAIL] gates: 包根不是已存在的目录: {pkg}", file=sys.stderr)
        sys.exit(2)
    ok, warn, fail = run_all(pkg)
    print("=" * 56)
    print(f"gates.py · OK={len(ok)} WARN={len(warn)} FAIL={len(fail)}")
    for m in ok:
        print(f"  [OK]   {m}")
    for m in warn:
        print(f"  [WARN] {m}")
    for m in fail:
        print(f"  [FAIL] {m}")
    print("=" * 56)
    sys.exit(2 if fail else (1 if warn else 0))


if __name__ == "__main__":
    main()
