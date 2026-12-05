#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""distill_prefill.py — 沉淀蒸馏证据预填（机械层脚本，判断层人工）。

从指定 run 目录机械提取蒸馏六段（R/I/A1/A2/E/B）的**预填候选**：
  R  段候选：诊断报告 / 审计报告中的原始证据路径行（含文件路径特征的行）
  A1 段候选：审计报告「脚本复跑读数」行 + 验收清单中显式含 PASS 标记的表格行
  A2 段候选：各阶段 STATUS.md 中的退回 / 中断记录（触发信号候选）

提取口径前置（唯一定义处 = references/workbuddy-expert-studio-run-metrics.md §5）：
  - A1 段只提取「审计报告（05-审计/ 下 .md）中含 exit 读数的行」与
    「验收清单（07-放行/ 下 .md）表格行中显式含 ✓ 或 PASS 的行」；
  - 承认现状缺陷：验收清单无统一 PASS 行机器可扫标记、门禁 exit 0 读数散落在
    审计报告自由文本节，故预填覆盖率可能 < 100%，残留项靠人工补。

闭式输出：候选片段清单 + 来源路径（JSON）。空 run / 无证据时输出空候选清单
并明示「无证据可预填」，不编造内容。

留人工：三关判定（可操作 / 可复用 / 独特）、六段意图与取舍表述——脚本只把
「翻找证据」的机械劳动省掉，不替史衡写结论。

用法：
  python3 scripts/distill_prefill.py <run 目录>
  python3 scripts/distill_prefill.py --help
退出码：0 = 正常完成（含无证据场景，输出空候选清单）；
        2 = 入参错误（run 目录不存在 / 不是目录）。
"""
import argparse
import json
import os
import re
import sys

# R 段：证据路径行——行内含类路径片段（目录/文件名 + 扩展名或斜杠路径）
PATH_LINE_RE = re.compile(
    r"(?:[\w\-.一-鿿]+/)+[\w\-.一-鿿]+\.(?:md|py|json|zip|yaml|yml|txt|png)")
# A1 段：exit 读数行
EXIT_LINE_RE = re.compile(r"exit\s*(?:code|=|码)?\s*[:：]?\s*\d", re.IGNORECASE)
# A1 段：验收清单 PASS 行（表格行内含 PASS 标记）
PASS_MARK_RE = re.compile(r"[Pp][Aa][Ss][Ss]|" + chr(0x2713))
# A2 段：退回 / 中断记录
A2_LINE_RE = re.compile(r"退回|回炉|中断|中止|截断")

NO_EVIDENCE = "无证据可预填"  # 空 run / 无证据时的明示文案（红证判据）


def _read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError):
        return None


def _list_md(root, subdir):
    """列出 run 目录某子目录下全部 .md 文件（不存在返回空清单）。"""
    d = os.path.join(root, subdir)
    if not os.path.isdir(d):
        return []
    out = []
    for base, _dirs, files in os.walk(d):
        for f in sorted(files):
            if f.lower().endswith(".md"):
                out.append(os.path.join(base, f))
    return sorted(out)


def _iter_lines(path):
    text = _read(path)
    if text is None:
        return
    for line in text.splitlines():
        s = line.strip()
        if s:
            yield s


def extract_r_candidates(run_dir):
    """R 段候选：诊断 / 审计报告中的证据路径行。"""
    cands = []
    for sub in ("01-诊断", "05-审计"):
        for path in _list_md(run_dir, sub):
            for line in _iter_lines(path):
                if PATH_LINE_RE.search(line):
                    cands.append({"segment": "R", "source": path, "text": line})
    return cands


def extract_a1_candidates(run_dir):
    """A1 段候选：审计报告 exit 读数行 + 验收清单 PASS 表格行。"""
    cands = []
    for path in _list_md(run_dir, "05-审计"):
        for line in _iter_lines(path):
            if EXIT_LINE_RE.search(line):
                cands.append({"segment": "A1", "source": path, "text": line})
    for path in _list_md(run_dir, "07-放行"):
        for line in _iter_lines(path):
            if line.startswith("|") and PASS_MARK_RE.search(line):
                cands.append({"segment": "A1", "source": path, "text": line})
    return cands


def extract_a2_candidates(run_dir):
    """A2 段候选：各阶段 STATUS.md 中的退回 / 中断记录。"""
    cands = []
    for entry in sorted(os.listdir(run_dir)):
        stage_dir = os.path.join(run_dir, entry)
        if not (os.path.isdir(stage_dir) and re.match(r"^\d{2}-", entry)):
            continue
        sf = os.path.join(stage_dir, "STATUS.md")
        if not os.path.isfile(sf):
            continue
        for line in _iter_lines(sf):
            if A2_LINE_RE.search(line):
                cands.append({"segment": "A2", "source": sf, "text": line})
    return cands


def distill_prefill(run_dir):
    """机械提取三段预填候选，返回结构化结果。"""
    r_c = extract_r_candidates(run_dir)
    a1_c = extract_a1_candidates(run_dir)
    a2_c = extract_a2_candidates(run_dir)
    total = len(r_c) + len(a1_c) + len(a2_c)
    return {
        "run_dir": os.path.abspath(run_dir),
        "candidates": {"R": r_c, "A1": a1_c, "A2": a2_c},
        "summary": {
            "R": len(r_c),
            "A1": len(a1_c),
            "A2": len(a2_c),
            "total": total,
            "note": (NO_EVIDENCE if total == 0 else
                     "候选为机械提取；三关判定与取舍表述留人工（史衡）"),
        },
    }


def build_parser():
    ap = argparse.ArgumentParser(
        prog="distill_prefill.py",
        description="沉淀蒸馏证据预填：从 run 目录机械提取 R/A1/A2 段候选片段"
                    "（带来源路径，JSON 输出）。无证据时输出空清单并明示「%s」，不编造。"
                    % NO_EVIDENCE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="退出码：0 = 正常完成（含无证据场景）；2 = run 目录不存在或不是目录。")
    ap.add_argument("run_dir", help="run 目录（含 01-诊断 / 05-审计 / 07-放行 等阶段子目录）")
    ap.add_argument("--pretty", action="store_true", help="JSON 缩进输出（默认单行）")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_dir = args.run_dir
    if not os.path.isdir(run_dir):
        print("[FAIL] distill_prefill: run 目录不存在或不是目录: %s" % run_dir,
              file=sys.stderr)
        return 2
    result = distill_prefill(run_dir)
    print(json.dumps(result, ensure_ascii=False,
                     indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
