#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_metrics_calc.py — run 级度量统计（闭式解析，零三方依赖，零外部调用）。

闭式解析某 run 目录下全部阶段目录的 STATUS.md，输出 JSON：
每阶段耗时 / 成员轮数 / 退回次数 + run 总耗时 + 与调度护栏（软 10 分钟 / 硬 20 分钟）的对照。

STATUS.md 机器可扫字段行口径见 references/workbuddy-expert-studio-run-metrics.md：
  metrics: 阶段 | 状态 | 成员轮数 | 起止时间
  状态枚举：completed / returned / truncated / interrupted
  起止时间：ISO 8601「起 ~ 止」（如 2026-10-26T00:57:00+08:00 ~ 2026-10-26T01:12:30+08:00）
容错口径：任何字段缺失 / 解析失败一律输出 "not_collected"（未采集），不报错崩溃；
按旧三行制书写（无 metrics 行）的 STATUS.md 照常解析出 stage / status，其余字段记 not_collected。

脚本只产出确定性计数与读数（机械层）；趋势判断与效率取舍留人工（判断层，
趋势判断须 >= 2 个 run 区间，见 references/workbuddy-expert-studio-run-metrics.md）。

用法：
  python3 scripts/run_metrics_calc.py <run 目录>
  python3 scripts/run_metrics_calc.py --help
退出码：0 = 正常完成（含 run 目录存在但无 STATUS.md，输出空清单并提示）；
        2 = 入参错误（run 目录不存在 / 不是目录）。
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

NOT_COLLECTED = "not_collected"  # 未采集（缺字段容错口径，见 run-metrics.md）

# 阶段目录约定（九阶段 SOP 固定目录名；目录名即阶段标识）
STAGE_DIR_RE = re.compile(r"^\d{2}-")
# 机器可扫字段行：metrics: 阶段 | 状态 | 成员轮数 | 起止时间
METRICS_LINE_RE = re.compile(r"^\s*metrics\s*[:：]\s*(.+)$",
                             re.IGNORECASE | re.MULTILINE)
# 旧三行制兼容：从「本阶段结论 / 下一阶段」行推断状态
CONCLUSION_RE = re.compile(r"^\s*本阶段结论\s*[:：]\s*(.+)$", re.MULTILINE)
NEXT_RE = re.compile(r"^\s*下一阶段\s*[:：]\s*(.+)$", re.MULTILINE)

STATUS_ENUM = ("completed", "returned", "truncated", "interrupted")

SOFT_LIMIT_MIN = 10  # 调度护栏软上限（分钟）
HARD_LIMIT_MIN = 20  # 调度护栏硬上限（分钟）


def _parse_dt(s):
    """解析 ISO 8601 时间戳；失败返回 None。容忍空格分隔与无秒写法。"""
    s = s.strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M%z",
                "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d %H:%M%z",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _norm_status(s):
    """状态字段归一：英文枚举直取；中文关键词映射；无法识别返回 NOT_COLLECTED。"""
    t = s.strip().lower()
    for v in STATUS_ENUM:
        if v in t:
            return v
    if "退回" in t or "回炉" in t:
        return "returned"
    if "截断" in t:
        return "truncated"
    if "中断" in t or "中止" in t:
        return "interrupted"
    if "完成" in t or "通过" in t or "结论" in t:
        return "completed"
    return NOT_COLLECTED


def parse_status_file(path):
    """解析单个 STATUS.md，返回阶段度量 dict（字段缺失一律 not_collected）。"""
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError):
        return None

    rec = {
        "status_file": path,
        "stage": NOT_COLLECTED,
        "status": NOT_COLLECTED,
        "member_turns": NOT_COLLECTED,
        "start_time": NOT_COLLECTED,
        "end_time": NOT_COLLECTED,
        "duration_minutes": NOT_COLLECTED,
    }

    m = METRICS_LINE_RE.search(text)
    if m:
        parts = [p.strip() for p in m.group(1).split("|")]
        if len(parts) >= 1 and parts[0]:
            rec["stage"] = parts[0]
        if len(parts) >= 2 and parts[1]:
            rec["status"] = _norm_status(parts[1])
        if len(parts) >= 3 and parts[2]:
            mt = re.search(r"\d+", parts[2])
            if mt:
                rec["member_turns"] = int(mt.group(0))
        if len(parts) >= 4 and parts[3]:
            tm = re.split(r"\s*~\s*", parts[3])
            if len(tm) == 2:
                st, et = _parse_dt(tm[0]), _parse_dt(tm[1])
                if st:
                    rec["start_time"] = tm[0].strip()
                if et:
                    rec["end_time"] = tm[1].strip()
                if st and et:
                    if et < st:
                        # 起止反向（止早于起）：读数不可信，duration 落 not_collected
                        # + 显式 note 告警（容错口径同族，见 run-metrics.md §二）；
                        # start_time/end_time 原样保留输出（事实读数）。
                        rec["note"] = ("end_time before start_time, "
                                       "duration not_collected")
                    else:
                        rec["duration_minutes"] = round(
                            (et - st).total_seconds() / 60.0, 2)

    # 旧三行制兼容：metrics 行缺失时从「本阶段结论 / 下一阶段」推断
    if rec["status"] == NOT_COLLECTED:
        cm = CONCLUSION_RE.search(text)
        nm = NEXT_RE.search(text)
        if cm:
            combined = cm.group(1) + (nm.group(1) if nm else "")
            rec["status"] = _norm_status(combined)
            if rec["status"] == NOT_COLLECTED:
                rec["status"] = "completed"  # 有结论行即视为已完成（旧三行制语义）
    return rec


def collect_run_metrics(run_dir):
    """闭式解析 run 目录全部阶段 STATUS.md，返回度量 dict。"""
    stages = []
    for entry in sorted(os.listdir(run_dir)):
        stage_dir = os.path.join(run_dir, entry)
        if not (os.path.isdir(stage_dir) and STAGE_DIR_RE.match(entry)):
            continue
        sf = os.path.join(stage_dir, "STATUS.md")
        if not os.path.isfile(sf):
            stages.append({
                "stage": entry,
                "status_file": sf,
                "status": NOT_COLLECTED,
                "member_turns": NOT_COLLECTED,
                "start_time": NOT_COLLECTED,
                "end_time": NOT_COLLECTED,
                "duration_minutes": NOT_COLLECTED,
                "note": "STATUS.md missing",
            })
            continue
        rec = parse_status_file(sf)
        if rec is None:
            continue
        if rec["stage"] == NOT_COLLECTED:
            rec["stage"] = entry  # 以目录名为阶段兜底标识
        stages.append(rec)

    def _guardrail(d):
        if not isinstance(d, (int, float)):
            return NOT_COLLECTED
        if d > HARD_LIMIT_MIN:
            return "over_hard"
        if d > SOFT_LIMIT_MIN:
            return "over_soft"
        return "within"

    for rec in stages:
        rec["guardrail"] = _guardrail(rec["duration_minutes"])

    durations = [r["duration_minutes"] for r in stages
                 if isinstance(r["duration_minutes"], (int, float))]
    starts = [_parse_dt(r["start_time"]) for r in stages
              if r["start_time"] != NOT_COLLECTED]
    ends = [_parse_dt(r["end_time"]) for r in stages
            if r["end_time"] != NOT_COLLECTED]
    starts = [d for d in starts if d]
    ends = [d for d in ends if d]
    # tz 归一：aware datetime 统一转 naive（去掉 tzinfo），naive 保持原样，
    # 使 max/min 比较同类型——混合 tz/无tz 写法同 run 时不得在比较处崩溃
    # （容错口径「不报错、不崩溃」，见 run-metrics.md §二）。
    # 仅影响 summary.total_span 的比较，不改各阶段 start/end/duration 的解析与输出。
    starts = [d.replace(tzinfo=None) if d.tzinfo is not None else d
              for d in starts]
    ends = [d.replace(tzinfo=None) if d.tzinfo is not None else d
            for d in ends]
    total_span = (round((max(ends) - min(starts)).total_seconds() / 60.0, 2)
                  if starts and ends else NOT_COLLECTED)

    return {
        "run_dir": os.path.abspath(run_dir),
        "stages": stages,
        "summary": {
            "stages_found": len(stages),
            "completed": sum(1 for r in stages if r["status"] == "completed"),
            "returned": sum(1 for r in stages if r["status"] == "returned"),
            "truncated": sum(1 for r in stages if r["status"] == "truncated"),
            "interrupted": sum(1 for r in stages if r["status"] == "interrupted"),
            "status_not_collected": sum(1 for r in stages if r["status"] == NOT_COLLECTED),
            "member_turns_total": (
                sum(r["member_turns"] for r in stages
                    if isinstance(r["member_turns"], int))
                if any(isinstance(r["member_turns"], int) for r in stages)
                else NOT_COLLECTED),
            "stage_duration_sum_minutes": (round(sum(durations), 2)
                                           if durations else NOT_COLLECTED),
            "run_total_span_minutes": total_span,
            "guardrail_limits_minutes": {"soft": SOFT_LIMIT_MIN, "hard": HARD_LIMIT_MIN},
        },
    }


def build_parser():
    ap = argparse.ArgumentParser(
        prog="run_metrics_calc.py",
        description="run 级度量统计：闭式解析 run 目录各阶段 STATUS.md，输出 JSON"
                    "（耗时 / 轮数 / 退回次数 / 护栏对照）。缺字段输出 not_collected（未采集）不报错。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="退出码：0 = 正常完成；2 = run 目录不存在或不是目录。")
    ap.add_argument("run_dir", help="run 目录（含 NN-阶段 子目录，各含 STATUS.md）")
    ap.add_argument("--pretty", action="store_true", help="JSON 缩进输出（默认单行）")
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    run_dir = args.run_dir
    if not os.path.isdir(run_dir):
        print("[FAIL] run_metrics_calc: run 目录不存在或不是目录: %s" % run_dir,
              file=sys.stderr)
        return 2
    result = collect_run_metrics(run_dir)
    if not result["stages"]:
        result["note"] = "no STATUS.md found in run directory"
    print(json.dumps(result, ensure_ascii=False,
                     indent=2 if args.pretty else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
