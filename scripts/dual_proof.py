#!/usr/bin/env python3
"""dual_proof.py — 门禁绿红双证自检（G003）。

每条门禁必须能判红也能判绿：好输入应过、坏输入应拦。
本脚本**调用 gates.py 的真实门禁函数**（不自写重实现副本）做负向对照，
覆盖 length / shard / version / G004 emoji / exec（脚本可执行性）/ 场景路由 /
构成完整性 / P0 视觉 / 死链 / 路径安全 / boundary / touchline / redflag /
preflight / orphan / table_pipe 等门禁。
用法：python3 scripts/dual_proof.py
"""
import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import quality_eval  # noqa: E402
import gates  # noqa: E402
import lead_guard  # noqa: E402
import verify  # noqa: E402

# G004 emoji 样本（用码点构造，避免本文件自身含 emoji 字面量而自伤）
EMOJI_SAMPLES = "".join(chr(c) for c in (0x2705, 0x274C))


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _write(path, s):
    with open(path, "w", encoding="utf-8") as f:
        f.write(s)


def _late_scenarios():
    """P0 落地（M1-M4）追加场景：新门禁与两个新脚本的绿红双证。

    绿证锚定真实包（PKG），红证用临时构造的最小包 / run 目录。
    由 main() 末尾调用（与既有场景同一输出序列）。
    """
    # ---- M1 三列表门禁（gates._observability_check）：绿证 = 真实包过；红证 = 删表必拦 ----
    assert not gates._observability_check(PKG)[2], \
        "observability: 绿证失败（真实包应过）"
    print("[OK] dual_proof observability: 绿证通过（真实包三列表要素齐全）")
    tmpM1 = tempfile.mkdtemp(prefix="dualproof_obs_")
    try:
        os.makedirs(os.path.join(tmpM1, "skills", "workbuddy-expert-studio-toolkit"))
        _write(os.path.join(tmpM1, "skills", "workbuddy-expert-studio-toolkit",
                            "contract.yaml"), "contract_version: \"0.0.0\"\n")
        os.makedirs(os.path.join(tmpM1, "agents"))
        _write(os.path.join(tmpM1, "agents",
                            "workbuddy-expert-studio-team-lead.md"),
               "# lead\n\n## 交互纪律（唯一定义处）\n\n1. 提问预算 <=3 次。\n")
        r = gates._observability_check(tmpM1)[2]
        assert any("三列表要素缺失" in x for x in r), \
            f"observability: 红证失败（无三列表应拦）{r}"
        print("[OK] dual_proof observability: 红证拦截（交互纪律节无三列表）")
    finally:
        shutil.rmtree(tmpM1, ignore_errors=True)

    # ---- M2 门控分级门禁（gates._degrade_clause_check）：绿证 = 真实包过；红证 = 缺节/缺条款必拦 ----
    assert not gates._degrade_clause_check(PKG)[2], \
        "degrade_clause: 绿证失败（真实包应过）"
    print("[OK] dual_proof degrade_clause: 绿证通过（contract 新节 + 六卡条款齐全）")
    tmpM2 = tempfile.mkdtemp(prefix="dualproof_deg_")
    try:
        os.makedirs(os.path.join(tmpM2, "skills", "workbuddy-expert-studio-toolkit"))
        _write(os.path.join(tmpM2, "skills", "workbuddy-expert-studio-toolkit",
                            "contract.yaml"), "contract_version: \"0.0.0\"\n")
        os.makedirs(os.path.join(tmpM2, "references"))
        os.makedirs(os.path.join(tmpM2, "agents"))
        _write(os.path.join(tmpM2, "references",
                            "workbuddy-expert-studio-contract.md"),
               "# 契约\n\n## 二、统一输出契约\n\n缺章即退回。\n\n## 三、消费输入声明\n\nx\n")
        for card in ("agent-diagnostician", "agent-architect", "agent-engineer",
                     "agent-auditor", "agent-packager", "agent-release-chronicler"):
            _write(os.path.join(tmpM2, "agents", card + ".md"),
                   "# %s\n\n## 回传要求（统一握手协议）\n\n五项。\n" % card)
        r = gates._degrade_clause_check(tmpM2)[2]
        assert any("门控分级" in x for x in r) and any("降级条款" in x for x in r), \
            f"degrade_clause: 红证失败（缺节 + 缺条款应拦）{r}"
        print("[OK] dual_proof degrade_clause: 红证拦截（contract 缺门控分级节 + 六卡缺降级条款）")
    finally:
        shutil.rmtree(tmpM2, ignore_errors=True)

    # ---- M3 run_metrics_calc：绿证 = 好 run 读数正确；红证 = 缺字段未采集 + 篡改读数变 ----
    sys.path.insert(0, HERE)
    import run_metrics_calc as rmc  # noqa: E402
    tmpM3 = tempfile.mkdtemp(prefix="dualproof_rmc_")
    try:
        os.makedirs(os.path.join(tmpM3, "01-x"))
        os.makedirs(os.path.join(tmpM3, "05-x"))
        p1 = os.path.join(tmpM3, "01-x", "STATUS.md")
        p5 = os.path.join(tmpM3, "05-x", "STATUS.md")
        _write(p1, "本阶段结论：完成。\n"
                   "metrics: 阶段 1 | completed | 12 | "
                   "2026-10-26T00:00:00+08:00 ~ 2026-10-26T00:05:00+08:00\n")
        _write(p5, "本阶段结论：被退回。\n"
                   "metrics: 阶段 5 | returned | 30 | "
                   "2026-10-26T01:00:00+08:00 ~ 2026-10-26T01:30:00+08:00\n")
        d = rmc.collect_run_metrics(tmpM3)
        assert d["summary"]["completed"] == 1 and d["summary"]["returned"] == 1, \
            f"run_metrics: 绿证失败 {d['summary']}"
        assert d["summary"]["member_turns_total"] == 42
        s5 = [r for r in d["stages"] if r["stage"] == "阶段 5"][0]
        assert s5["guardrail"] == "over_hard" and s5["duration_minutes"] == 30.0
        print("[OK] dual_proof run_metrics: 绿证通过（metrics 行解析 + 护栏对照正确）")
        # 红证①：字段缺失 -> not_collected，不崩溃
        _write(p1, "本阶段结论：骨架合格。\n关键产物：DIAGNOSIS.md。\n")
        d = rmc.collect_run_metrics(tmpM3)
        s1 = [r for r in d["stages"] if r["stage"] == "01-x"][0]
        assert s1["member_turns"] == rmc.NOT_COLLECTED \
            and s1["duration_minutes"] == rmc.NOT_COLLECTED, \
            f"run_metrics: 红证①失败（缺字段应为 not_collected）{s1}"
        print("[OK] dual_proof run_metrics: 红证拦截①（字段缺失 -> 未采集，不崩溃）")
        # 红证②：篡改状态字段 -> 读数随之变化（证明真读文件）
        _write(p5, _read(p5).replace("returned", "completed"))
        d = rmc.collect_run_metrics(tmpM3)
        assert d["summary"]["returned"] == 0, \
            f"run_metrics: 红证②失败（篡改后 returned 应为 0）{d['summary']}"
        print("[OK] dual_proof run_metrics: 红证拦截②（篡改状态字段 -> 读数随之变化）")
    finally:
        shutil.rmtree(tmpM3, ignore_errors=True)

    # ---- M3b run_metrics_calc 混合 tz：绿证 = 混合 tz/无tz 同 run 不崩溃且 total_span 正确 ----
    # 锁死 P2-② 修复（collect_run_metrics tz 归一环）：修前 TypeError 崩溃 exit=1，
    # 修后 exit=0。total_span 手工核算：aware 起 00:57:00(+08:00) -> naive 止 01:45 = 48.0 分钟。
    tmpM3b = tempfile.mkdtemp(prefix="dualproof_rmc_mixtz_")
    try:
        os.makedirs(os.path.join(tmpM3b, "01-x"))
        os.makedirs(os.path.join(tmpM3b, "02-x"))
        _write(os.path.join(tmpM3b, "01-x", "STATUS.md"),
               "metrics: 01-x | completed | 2 | "
               "2026-10-26T00:57:00+08:00 ~ 2026-10-26T01:12:30+08:00\n")
        _write(os.path.join(tmpM3b, "02-x", "STATUS.md"),
               "metrics: 02-x | completed | 2 | "
               "2026-10-26T01:30 ~ 2026-10-26T01:45\n")
        d = rmc.collect_run_metrics(tmpM3b)  # 修前此处抛 TypeError（绿证即拦）
        span = d["summary"]["run_total_span_minutes"]
        assert span == 48.0, \
            f"run_metrics 混合tz: 绿证失败（total_span 应为 48.0）{span}"
        print("[OK] dual_proof run_metrics 混合tz: 绿证通过"
              "（混合 tz/无tz 同 run 不崩溃 + total_span=48.0 与手工核算一致）")
    finally:
        shutil.rmtree(tmpM3b, ignore_errors=True)

    # ---- M3c run_metrics_calc HH:MM 简写：红证 = 三项 not_collected 且不崩溃 ----
    # 锁死 run-metrics.md L33 边界（必须带完整日期，HH:MM 简写不解析），
    # 防有人「好心」补简写兼容导致回归——补兼容后本断言失败即拦。
    tmpM3c = tempfile.mkdtemp(prefix="dualproof_rmc_hhmm_")
    try:
        os.makedirs(os.path.join(tmpM3c, "01-x"))
        _write(os.path.join(tmpM3c, "01-x", "STATUS.md"),
               "metrics: 01-x | completed | 2 | 00:57 ~ 01:12\n")
        d = rmc.collect_run_metrics(tmpM3c)  # 不崩溃即过半
        s1 = d["stages"][0]
        assert s1["start_time"] == rmc.NOT_COLLECTED \
            and s1["end_time"] == rmc.NOT_COLLECTED \
            and s1["duration_minutes"] == rmc.NOT_COLLECTED, \
            f"run_metrics HH:MM: 红证失败（简写应 not_collected，疑似被补兼容）{s1}"
        print("[OK] dual_proof run_metrics HH:MM: 红证拦截"
              "（HH:MM 简写三项 not_collected 且不崩溃，锁死文献 L33 边界）")
    finally:
        shutil.rmtree(tmpM3c, ignore_errors=True)

    # ---- M3d run_metrics_calc 回归锁：绿证 = 8 种含完整日期写法逐一解析成功 ----
    # 覆盖诊断 §4 矩阵 M2-M8（T/空格分隔 x 带秒/无秒 x 带tz/无tz），分无tz/带tz
    # 两目录避免混合比较干扰；防修 _parse_dt 时误删格式串——删串即 not_collected 拦。
    tmpM3d = tempfile.mkdtemp(prefix="dualproof_rmc_fmt_")
    try:
        fmt_cases_naive = [
            ("01-t-nosec", "2026-10-26T00:57 ~ 2026-10-26T01:12", 15.0),
            ("02-t-sec", "2026-10-26T00:57:00 ~ 2026-10-26T01:12:30", 15.5),
            ("03-sp-nosec", "2026-10-26 00:57 ~ 2026-10-26 01:12", 15.0),
            ("04-sp-sec", "2026-10-26 00:57:00 ~ 2026-10-26 01:12:30", 15.5),
        ]
        fmt_cases_aware = [
            ("01-t-sec-tz", "2026-10-26T00:57:00+08:00 ~ 2026-10-26T01:12:30+08:00", 15.5),
            ("02-t-nosec-tz", "2026-10-26T00:57+08:00 ~ 2026-10-26T01:12+08:00", 15.0),
            ("03-sp-sec-tz", "2026-10-26 00:57:00+08:00 ~ 2026-10-26 01:12:30+08:00", 15.5),
            ("04-sp-nosec-tz", "2026-10-26 00:57+08:00 ~ 2026-10-26 01:12+08:00", 15.0),
        ]
        for sub, cases in (("naive", fmt_cases_naive), ("aware", fmt_cases_aware)):
            rundir = os.path.join(tmpM3d, sub)
            for dname, span_txt, _exp in cases:
                os.makedirs(os.path.join(rundir, dname))
                _write(os.path.join(rundir, dname, "STATUS.md"),
                       "metrics: %s | completed | 2 | %s\n" % (dname, span_txt))
            d = rmc.collect_run_metrics(rundir)
            by_stage = {r["stage"]: r for r in d["stages"]}
            for dname, _span_txt, exp in cases:
                got = by_stage[dname]["duration_minutes"]
                assert got == exp, \
                    (f"run_metrics 回归锁: 绿证失败（{sub}/{dname} duration "
                     f"应为 {exp}，疑似 _parse_dt 格式串被误删）got={got}")
        print("[OK] dual_proof run_metrics 回归锁: 绿证通过"
              "（8 种含日期写法逐一解析成功，duration 全部符合预期）")
    finally:
        shutil.rmtree(tmpM3d, ignore_errors=True)

    # ---- M3e run_metrics_calc 反向起止（P-008）：红证 = 止早于起 -> duration not_collected
    #      + note 告警 + 不污染 sum + guardrail 不误标 within；绿证 = 同 run 正常阶段不受影响 ----
    # 锁死 run-metrics.md §二新增边界（反向起止按不可信读数落 not_collected）：
    # 反向样本起 10:05 止 10:00（修前产出 duration=-5.0 且 guardrail 误标 "within"，
    # 负值进 sum 吞掉正常阶段 62.5%，见 P-008 诊断 §3）；修后 duration 必须
    # not_collected、note 非空、guardrail 不为 "within"、sum 只含正常阶段 8.0。
    tmpM3e = tempfile.mkdtemp(prefix="dualproof_rmc_reverse_")
    try:
        os.makedirs(os.path.join(tmpM3e, "01-x"))
        os.makedirs(os.path.join(tmpM3e, "02-x"))
        _write(os.path.join(tmpM3e, "01-x", "STATUS.md"),
               "metrics: 01-x | completed | 2 | "
               "2026-10-26T10:05:00+08:00 ~ 2026-10-26T10:00:00+08:00\n")
        _write(os.path.join(tmpM3e, "02-x", "STATUS.md"),
               "metrics: 02-x | completed | 2 | "
               "2026-10-26T11:00:00+08:00 ~ 2026-10-26T11:08:00+08:00\n")
        d = rmc.collect_run_metrics(tmpM3e)  # 不崩溃即过半
        s1 = [r for r in d["stages"] if r["stage"] == "01-x"][0]
        s2 = [r for r in d["stages"] if r["stage"] == "02-x"][0]
        # 红证①：反向阶段 duration 落 not_collected 且附告警 note（事实读数原样保留）
        assert s1["duration_minutes"] == rmc.NOT_COLLECTED, \
            (f"run_metrics 反向起止: 红证失败（duration 应为 not_collected，"
             f"疑似拦截被回退）{s1}")
        assert "note" in s1 and "before start_time" in s1["note"], \
            f"run_metrics 反向起止: 红证失败（应附起止反向告警 note）{s1}"
        assert s1["start_time"] != rmc.NOT_COLLECTED \
            and s1["end_time"] != rmc.NOT_COLLECTED, \
            f"run_metrics 反向起止: 红证失败（起止事实读数应原样保留）{s1}"
        assert s1["guardrail"] != "within", \
            f"run_metrics 反向起止: 红证失败（guardrail 不得误标 within）{s1}"
        # 红证②：负值不进 sum——sum 只含正常阶段 8.0（修前实测被吞成 3.0）
        assert d["summary"]["stage_duration_sum_minutes"] == 8.0, \
            (f"run_metrics 反向起止: 红证失败（sum 应为 8.0 不含负值）"
             f"{d['summary']['stage_duration_sum_minutes']}")
        print("[OK] dual_proof run_metrics 反向起止: 红证拦截"
              "（duration not_collected + note 告警 + guardrail 非 within + sum=8.0 不含负值）")
        # 绿证：同 run 正常阶段不受影响（duration 正常入 sum、guardrail 正常对照）
        assert s2["duration_minutes"] == 8.0 and "note" not in s2 \
            and s2["guardrail"] == "within", \
            f"run_metrics 反向起止: 绿证失败（正常阶段应不受影响）{s2}"
        print("[OK] dual_proof run_metrics 反向起止: 绿证通过"
              "（同 run 正常阶段 duration=8.0 正常入 sum、guardrail=within）")
    finally:
        shutil.rmtree(tmpM3e, ignore_errors=True)

    # ---- M4 distill_prefill：绿证 = 候选带来源路径且存在；红证 = 空 run 空清单不编造 ----
    import distill_prefill as dpf  # noqa: E402
    tmpM4 = tempfile.mkdtemp(prefix="dualproof_dpf_")
    try:
        os.makedirs(os.path.join(tmpM4, "01-诊断"))
        os.makedirs(os.path.join(tmpM4, "05-审计"))
        os.makedirs(os.path.join(tmpM4, "07-放行"))
        _write(os.path.join(tmpM4, "01-诊断", "诊断报告.md"),
               "# 诊断\n证据见 03-源码/实现记录.md 第 3 节\n")
        _write(os.path.join(tmpM4, "05-审计", "体检报告.md"),
               "verify.py exit=0 复核通过\n")
        _write(os.path.join(tmpM4, "07-放行", "验收清单.md"),
               "| 项 | 结果 |\n| 版本 | PASS |\n")
        _write(os.path.join(tmpM4, "01-诊断", "STATUS.md"),
               "本阶段结论：被退回一次后完成。\n")
        d = dpf.distill_prefill(tmpM4)
        assert d["summary"]["R"] >= 1 and d["summary"]["A1"] >= 2 \
            and d["summary"]["A2"] >= 1, f"distill: 绿证失败 {d['summary']}"
        for seg in ("R", "A1", "A2"):
            for c in d["candidates"][seg]:
                assert os.path.isfile(c["source"]), c["source"]
        print("[OK] dual_proof distill_prefill: 绿证通过（候选带来源路径且路径存在）")
        tmpM4e = tempfile.mkdtemp(prefix="dualproof_dpf_empty_")
        try:
            os.makedirs(os.path.join(tmpM4e, "01-诊断"))
            d = dpf.distill_prefill(tmpM4e)
            assert d["summary"]["total"] == 0 \
                and d["summary"]["note"] == dpf.NO_EVIDENCE, \
                f"distill: 红证失败（空 run 应空清单+明示）{d['summary']}"
            print("[OK] dual_proof distill_prefill: 红证拦截（空 run -> 空候选清单，明示「无证据可预填」）")
        finally:
            shutil.rmtree(tmpM4e, ignore_errors=True)
    finally:
        shutil.rmtree(tmpM4, ignore_errors=True)

    print("[OK] dual_proof late: M1-M4 场景绿红双证通过")


def _length_fail(pkg):
    _o, _w, f = gates._length_check(pkg)
    return f


def assert_dual(gate, good, bad, label):
    g = gate(good)
    b = gate(bad)
    assert g is True, f"{label}: 绿证失败（好输入应过）"
    assert b is False, f"{label}: 红证失败（坏输入应拦）"
    print(f"[OK] dual_proof {label}: 绿证通过 + 红证拦截")


def scenario_gate_ok(pkg, meta):
    r = quality_eval.check_scenario_routing(pkg, "plugin", meta)
    return r["penalty"] == 0


def build_parser():
    ap = argparse.ArgumentParser(
        prog="dual_proof.py",
        description="门禁绿红双证自检（G003）：调用 gates.py 真实门禁函数，好输入过 / 坏输入拦。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="退出码：0=全部双证通过；非 0=某条绿证/红证失败（断言失败）。")
    return ap


BAD_LEAD_MD = (
    "# 主理人\n\n"
    "| 场景 | 目标用户 |\n"
    "|---|---|\n"
    "| 教学 | 教师 |\n"
)


def _pkg_fingerprint(root):
    """全包文本指纹（文件数 + 内容 sha256 前 16 位）。用于证明变异真的落地。"""
    h = hashlib.sha256()
    n = 0
    for r, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
        for f in sorted(files):
            fp = os.path.join(r, f)
            rel = os.path.relpath(fp, root).replace(os.sep, "/")
            h.update(rel.encode("utf-8"))
            with open(fp, "rb") as fh:
                h.update(fh.read())
            n += 1
    return f"{n}:{h.hexdigest()[:16]}"


def main(argv=None):
    build_parser().parse_args(argv)

    # ---- lead guard：真实策略自检 + 静态作用域绿证 + 缺 guard 红证 ----
    lg_failures = lead_guard.self_test()
    assert not lg_failures, f"lead_guard: 策略绿红自检失败 {lg_failures}"
    print("[OK] dual_proof lead_guard: 编排/六成员绿证 + 专业工具/未知/wrapper 绕过红证通过")
    assert not gates._lead_guard_check(PKG)[2], \
        f"lead_guard: 静态绿证失败 {gates._lead_guard_check(PKG)[2]}"
    print("[OK] dual_proof lead_guard_scope: 绿证通过（仅 lead scoped hook，六成员隔离）")
    tmpLG = tempfile.mkdtemp(prefix="dualproof_leadguard_")
    try:
        os.makedirs(os.path.join(tmpLG, ".codebuddy-plugin"))
        shutil.copytree(os.path.join(PKG, "agents"), os.path.join(tmpLG, "agents"))
        shutil.copy2(os.path.join(PKG, ".codebuddy-plugin", "plugin.json"),
                     os.path.join(tmpLG, ".codebuddy-plugin", "plugin.json"))
        os.makedirs(os.path.join(tmpLG, "scripts"))
        guard_copy = os.path.join(tmpLG, "scripts", "lead_guard.py")
        shutil.copy2(os.path.join(PKG, "scripts", "lead_guard.py"), guard_copy)
        shutil.copy2(os.path.join(PKG, "scripts", "lead_guard.sh"),
                     os.path.join(tmpLG, "scripts", "lead_guard.sh"))
        before = _pkg_fingerprint(tmpLG)
        os.remove(guard_copy)
        after = _pkg_fingerprint(tmpLG)
        assert before != after, "lead_guard_scope: 红证变异未落地（guard 移除前后指纹不变）"
        r = gates._lead_guard_check(tmpLG)[2]
        assert any("lead_guard.py 缺失" in m for m in r), \
            f"lead_guard_scope: 红证失败（缺 guard 应拦）{r}"
        print("[OK] dual_proof lead_guard_scope: 红证拦截（lead 有 hook 但 guard 缺失）")
    finally:
        shutil.rmtree(tmpLG, ignore_errors=True)

    # ---- TOOLDEF-001：实际技能遍历绿证 + 缺 frontmatter 字段红证 ----
    checked, errors = verify.skill_frontmatter_errors(PKG)
    assert checked == 3 and not errors, \
        f"TOOLDEF-001: 绿证失败（本团三个实际技能应全过）checked={checked} errors={errors}"
    print("[OK] dual_proof TOOLDEF-001: 绿证通过（被测包实际三个技能均检查）")
    tmpTD = tempfile.mkdtemp(prefix="dualproof_tooldef_")
    try:
        skill = os.path.join(tmpTD, "skills", "custom-skill")
        os.makedirs(skill)
        good_skill = ("---\ndescription: x\ndescription_zh: 测试\ndescription_en: test\n"
                      "version: \"1.0.0\"\nauthor: tester\n---\n# custom\n")
        _write(os.path.join(skill, "SKILL.md"), good_skill)
        checked, errors = verify.skill_frontmatter_errors(tmpTD)
        assert checked == 1 and not errors, \
            f"TOOLDEF-001: 第三方绿证失败 checked={checked} errors={errors}"
        print("[OK] dual_proof TOOLDEF-001: 第三方自定义技能绿证通过（无工坊技能名误报）")
        _write(os.path.join(skill, "SKILL.md"), good_skill.replace("author: tester\n", ""))
        checked, errors = verify.skill_frontmatter_errors(tmpTD)
        assert checked == 1 and any("author" in e for e in errors), \
            f"TOOLDEF-001: 缺字段红证失败 {errors}"
        print("[OK] dual_proof TOOLDEF-001: 红证拦截（实际技能缺 author）")
    finally:
        shutil.rmtree(tmpTD, ignore_errors=True)

    # ---- 技能符号链接边界：真实目录绿证；目录/SKILL 链接越界均在读取前拦截 ----
    tmpSL = tempfile.mkdtemp(prefix="dualproof_skill_symlink_")
    try:
        inside = os.path.join(tmpSL, "pkg")
        outside = os.path.join(tmpSL, "outside")
        os.makedirs(os.path.join(inside, "skills", "safe"))
        os.makedirs(outside)
        good_skill = ("---\ndescription: x\ndescription_zh: 测试\ndescription_en: test\n"
                      "version: \"1.0.0\"\nauthor: tester\n---\n# safe\n")
        outside_skill = os.path.join(outside, "SKILL.md")
        _write(os.path.join(inside, "skills", "safe", "SKILL.md"), good_skill)
        _write(outside_skill, good_skill.replace("author: tester\n", ""))
        checked, errors = verify.skill_frontmatter_errors(inside)
        assert checked == 1 and not errors, f"skill_symlink: 绿证失败 {errors}"
        print("[OK] dual_proof skill_symlink: 绿证通过（根内真实技能目录）")
        os.symlink(outside, os.path.join(inside, "skills", "escape"))
        checked, errors = verify.skill_frontmatter_errors(inside)
        assert checked == 2 and any("skills/escape: 禁止符号链接目录" == e for e in errors), \
            f"skill_symlink: 目录红证失败 {errors}"
        assert not any("description_zh" in e or "author" in e for e in errors), \
            f"skill_symlink: 不应读取包外 frontmatter {errors}"
        print("[OK] dual_proof skill_symlink: 红证拦截（越界目录链接，未读取外部 frontmatter）")
        os.remove(os.path.join(inside, "skills", "safe", "SKILL.md"))
        os.symlink(outside_skill, os.path.join(inside, "skills", "safe", "SKILL.md"))
        checked, errors = verify.skill_frontmatter_errors(inside)
        assert any("skills/safe/SKILL.md: 禁止符号链接文件" == e for e in errors), \
            f"skill_symlink: 文件红证失败 {errors}"
        print("[OK] dual_proof skill_symlink: 红证拦截（越界 SKILL.md 文件链接）")
    finally:
        shutil.rmtree(tmpSL, ignore_errors=True)

    # ---- zip 单一校验根：安全解包根绿证 + 归档内容缺字段红证 + 路径/链接红证 ----
    import zipfile
    tmpZIP = tempfile.mkdtemp(prefix="dualproof_zip_root_")
    try:
        src = os.path.join(tmpZIP, "workbuddy-expert-studio")
        shutil.copytree(PKG, src, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        zip_path = os.path.join(tmpZIP, "good.zip")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for root, dirs, files in os.walk(src):
                dirs.sort()
                for name in sorted(files):
                    fp = os.path.join(root, name)
                    archive.write(fp, os.path.relpath(fp, tmpZIP))
        root, temp, count, top = verify.extract_validation_root(zip_path)
        try:
            assert top == "workbuddy-expert-studio" and count >= 70
            assert not verify.skill_frontmatter_errors(root)[1]
            assert os.access(os.path.join(root, "scripts", "lead_guard.sh"), os.X_OK)
        finally:
            shutil.rmtree(temp)
        assert not os.path.exists(temp), "zip_root: 解包临时目录未清理"
        print("[OK] dual_proof zip_root: 绿证通过（安全解包根实检三技能 + 权限恢复 + 临时目录清理）")
        bad_zip = os.path.join(tmpZIP, "bad.zip")
        target = "workbuddy-expert-studio/skills/workbuddy-expert-studio-local-trial/SKILL.md"
        with zipfile.ZipFile(zip_path) as source, zipfile.ZipFile(bad_zip, "w") as archive:
            for info in source.infolist():
                payload = source.read(info)
                if info.filename == target:
                    text = payload.decode("utf-8")
                    assert "author:" in text, "zip_root: 红证变异未落地（无 author 可删）"
                    payload = text.replace("author:", "removed_author:", 1).encode("utf-8")
                archive.writestr(info, payload)
        root, temp, _count, _top = verify.extract_validation_root(bad_zip)
        try:
            checked, errors = verify.skill_frontmatter_errors(root)
            assert checked == 3 and any("local-trial" in e and "author" in e for e in errors), \
                f"zip_root: 缺 author 红证失败 {errors}"
        finally:
            shutil.rmtree(temp)
        print("[OK] dual_proof zip_root: 红证拦截（zip 内 local-trial 缺 author，不读源目录）")
        for entry, kind in (("workbuddy-expert-studio/../escape", "路径穿越"),
                            ("workbuddy-expert-studio/link", "符号链接")):
            attack_zip = os.path.join(tmpZIP, kind + ".zip")
            with zipfile.ZipFile(attack_zip, "w") as archive:
                if kind == "符号链接":
                    info = zipfile.ZipInfo(entry)
                    info.create_system = 3
                    info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(info, "../../outside")
                else:
                    archive.writestr(entry, "bad")
            try:
                verify.extract_validation_root(attack_zip)
                raise AssertionError("zip_root: %s 条目未拦截" % kind)
            except verify.ZipValidationError:
                pass
        print("[OK] dual_proof zip_root: 红证拦截（路径穿越 + 符号链接条目）")
    finally:
        shutil.rmtree(tmpZIP, ignore_errors=True)

    # ---- 长度门禁：调用 gates._length_check 真实实现（不再自写重实现副本）----
    tmp0 = tempfile.mkdtemp(prefix="dualproof_length_")
    try:
        os.makedirs(os.path.join(tmp0, "agents"))
        _write(os.path.join(tmp0, "agents", "a.md"), "# a\n" + "正常长度的指令文本")
        assert not _length_fail(tmp0), "length: 绿证失败（未超长却 FAIL）"
        print("[OK] dual_proof length: 绿证通过（未超长文件）")
        _write(os.path.join(tmp0, "agents", "a.md"), "x" * 25000)
        assert _length_fail(tmp0), "length: 红证失败（超长文件应 FAIL）"
        print("[OK] dual_proof length_negctrl: 红证拦截（注入超长文件）")
    finally:
        shutil.rmtree(tmp0, ignore_errors=True)

    # ---- 清单门禁（gates._shard_check）：绿证 = 条目都在；红证 = 缺条目必拦 ----
    tmpS = tempfile.mkdtemp(prefix="dualproof_shard_")
    try:
        os.makedirs(os.path.join(tmpS, ".codebuddy-plugin"))
        os.makedirs(os.path.join(tmpS, "agents"))
        os.makedirs(os.path.join(tmpS, "skills", "s1"))
        _write(os.path.join(tmpS, "agents", "lead.md"), "# lead\n")
        _write(os.path.join(tmpS, ".codebuddy-plugin", "plugin.json"),
               json.dumps({"agents": ["./agents/lead.md"], "skills": ["./skills/s1"]}))
        assert not gates._shard_check(tmpS)[2], "shard: 绿证失败（条目都存在却 FAIL）"
        print("[OK] dual_proof shard: 绿证通过（清单条目全部存在）")
        _write(os.path.join(tmpS, ".codebuddy-plugin", "plugin.json"),
               json.dumps({"agents": ["./agents/missing.md"], "skills": ["./skills/s1"]}))
        assert gates._shard_check(tmpS)[2], "shard: 红证失败（缺条目应 FAIL）"
        print("[OK] dual_proof shard: 红证拦截（agents 条目缺失）")
    finally:
        shutil.rmtree(tmpS, ignore_errors=True)

    # ---- 版本真源（gates.embedded_version_scan）：绿证 = 假红已关 + 召回未丢；红证 = 漂移必拦 ----
    #   假红夹具（G003：假红与假绿同等对待）：文档里「斜杠 + 三段数字」（如 `/93.184.216`）无
    #   标识符前缀，**不得**被当成内嵌版本串；真版本必带标识符前缀（本包 UA 串即 `<名>/x.y.z`）。
    #   版本号一律用 ".join([...])" 动态构造，避免本文件源码出现 `/x.y.z` 字面量自伤本门禁。
    tmpV = tempfile.mkdtemp(prefix="dualproof_version_")
    try:
        os.makedirs(os.path.join(tmpV, "skills", "note"))
        good_v = ".".join(["1", "0", "0"])   # -> 1.0.0
        bad_v = ".".join(["2", "3", "4"])    # -> 2.3.4

        # 绿证（假红已关）：同一文件含「斜杠+三段数字」假红片段 + IPv4(带端口) + 合法版本串，
        #                  扫描须**只**识别出合法版本、其余 0 误判。
        _write(os.path.join(tmpV, "skills", "note", "a.py"),
               "NOTE = 'see /93.184.216 in docs'\n"
               "URL = 'http://127.0.0.1:18099/x'\n"
               "UA = 'wbes/%s'\n" % good_v)
        emb, bad = gates.embedded_version_scan(tmpV, good_v)
        assert emb == [("skills/note/a.py", good_v)] and not bad, \
            f"version: 绿证失败（假红未关：/93.184.216 等被误判；embedded={emb} bad={bad}）"
        print("[OK] dual_proof version: 绿证通过（假红已关：斜杠+三段数字/IPv4 不误判，仅识别内嵌版本串）")

        # 绿证2（召回未丢）：合法标识符前缀（字母/数字/_/-）的版本串必须被识别。
        _write(os.path.join(tmpV, "skills", "note", "a.py"), "UA = 'web-crawler/%s'\n" % good_v)
        emb2, _bad2 = gates.embedded_version_scan(tmpV, good_v)
        assert emb2 == [("skills/note/a.py", good_v)], \
            f"version: 绿证2 失败（标识符前缀版本串漏检；embedded={emb2}）"
        print("[OK] dual_proof version: 绿证2 通过（标识符前缀版本串召回未丢）")

        # 红证（真会红）：版本串漂移（!= expected）必须被判 bad。
        _write(os.path.join(tmpV, "skills", "note", "a.py"), "UA = 'wbes/%s'\n" % bad_v)
        _emb, bad = gates.embedded_version_scan(tmpV, good_v)
        assert bad == [("skills/note/a.py", bad_v)], \
            f"version: 红证失败（漂移应报 bad；bad={bad}）"
        print("[OK] dual_proof version: 红证拦截（内嵌版本串漂移 != plugin.version）")
    finally:
        shutil.rmtree(tmpV, ignore_errors=True)

    # ---- 版本扫描 yaml 纳入（Fix-2）：绿证 = yaml 一致版本串放行不拦；红证 = yaml 埋漂移版本必拦 ----
    #   缺口：原 embedded_version_scan 只扫 .py/.js/.sh，contract.yaml 的 UA 版本漂移无判据拦截。
    tmpVY = tempfile.mkdtemp(prefix="dualproof_version_yaml_")
    try:
        os.makedirs(os.path.join(tmpVY, "skills", "note"))
        exp_v = ".".join(["1", "1", "0"])    # -> 1.1.0
        drift_v = ".".join(["9", "9", "9"])  # -> 9.9.9

        # 绿证：skills/scripts 下 yaml 含与 expected 一致的版本串，应识别但不判 bad（放行不拦）
        _write(os.path.join(tmpVY, "skills", "note", "contract.yaml"),
               "contract_version: \"%s\"\nuser_agent: \"demo-agent/%s\"\n" % (exp_v, exp_v))
        emb, bad = gates.embedded_version_scan(tmpVY, exp_v)
        assert emb == [("skills/note/contract.yaml", exp_v)] and not bad, \
            f"version_yaml: 绿证失败（一致 yaml 版本串应放行不拦；embedded={emb} bad={bad}）"
        print("[OK] dual_proof version_yaml: 绿证通过（yaml 一致版本串被识别且不拦）")

        # 红证：yaml 埋漂移版本号（!= expected）必须入 bad_list 被拦
        _write(os.path.join(tmpVY, "skills", "note", "contract.yaml"),
               "contract_version: \"%s\"\nuser_agent: \"demo-agent/%s\"\n" % (exp_v, drift_v))
        emb2, bad2 = gates.embedded_version_scan(tmpVY, exp_v)
        assert bad2 == [("skills/note/contract.yaml", drift_v)], \
            f"version_yaml: 红证失败（yaml 漂移应报 bad；embedded={emb2} bad={bad2}）"
        print("[OK] dual_proof version_yaml: 红证拦截（yaml 内嵌版本串漂移入 bad_list）")
    finally:
        shutil.rmtree(tmpVY, ignore_errors=True)

    # ---- G004 emoji（gates.emoji_scan）：绿证 = 无 emoji；红证 = 注入 emoji 必拦 ----
    tmpE = tempfile.mkdtemp(prefix="dualproof_emoji_")
    try:
        os.makedirs(os.path.join(tmpE, "scripts"))
        _write(os.path.join(tmpE, "scripts", "a.py"), "print('[OK] fine')\n")
        assert not gates.emoji_scan(tmpE, EMOJI_SAMPLES), "emoji: 绿证失败（无 emoji 却命中）"
        print("[OK] dual_proof emoji(G004): 绿证通过（纯文本标记）")
        _write(os.path.join(tmpE, "scripts", "a.py"),
               "print('done " + EMOJI_SAMPLES[0] + "')\n")
        assert gates.emoji_scan(tmpE, EMOJI_SAMPLES), "emoji: 红证失败（含 emoji 应命中）"
        print("[OK] dual_proof emoji(G004): 红证拦截（脚本输出含 emoji）")
    finally:
        shutil.rmtree(tmpE, ignore_errors=True)

    # ---- 脚本可执行性门禁（gates._exec_check）：绿证 = 好脚本过；红证 = 注入语法错误必拦 ----
    tmpX = tempfile.mkdtemp(prefix="dualproof_exec_")
    try:
        os.makedirs(os.path.join(tmpX, "scripts"))
        _write(os.path.join(tmpX, "scripts", "good.py"),
               "import argparse\n"
               "def main():\n"
               "    ap = argparse.ArgumentParser()\n"
               "    ap.add_argument('x', nargs='?')\n"
               "    ap.parse_args()\n"
               "if __name__ == '__main__':\n"
               "    main()\n")
        _o, _w, f = gates._exec_check(tmpX)
        assert not f, f"exec: 绿证失败（好脚本应过）{f}"
        print("[OK] dual_proof exec: 绿证通过（可编译 + --help 冒烟）")
        _write(os.path.join(tmpX, "scripts", "broken.py"), "def broken(:\n    pass\n")
        _o, _w, f = gates._exec_check(tmpX)
        assert any("broken.py" in m for m in f), f"exec: 红证失败（注入 def broken(: 应被拦）{f}"
        print("[OK] dual_proof exec: 红证拦截（注入 `def broken(:` 语法错误）")
    finally:
        shutil.rmtree(tmpX, ignore_errors=True)

    #   绿证 = 真实包场景路由全过（表在 / 三场景齐 / 关键词有落点 / 回退可用）
    #   红证 = 临时包注入缺「附加门禁」列的残缺路由表，必须被拦
    with open(os.path.join(PKG, ".codebuddy-plugin", "plugin.json"), encoding="utf-8") as fh:
        meta = json.load(fh)
    assert scenario_gate_ok(PKG, meta), "scenario_routing: 绿证失败（当前包场景路由应全过）"
    print("[OK] dual_proof scenario_routing: 绿证通过（真实包场景路由全过）")
    tmp = tempfile.mkdtemp(prefix="dualproof_bad_scene_")
    try:
        os.makedirs(os.path.join(tmp, ".codebuddy-plugin"))
        os.makedirs(os.path.join(tmp, "agents"))
        bad_meta = {
            "name": "bad", "plugin": "bad", "expertType": "team",
            "agentName": "lead", "teamInfo": {"leadAgent": "lead"},
            "quickPrompts": [],
        }
        with open(os.path.join(tmp, ".codebuddy-plugin", "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(bad_meta, f, ensure_ascii=False)
        with open(os.path.join(tmp, "agents", "lead.md"), "w", encoding="utf-8") as f:
            f.write(BAD_LEAD_MD)
        assert not scenario_gate_ok(tmp, bad_meta), \
            "scenario_routing: 红证失败（残缺路由表应被拦）"
        print("[OK] dual_proof scenario_routing: 红证拦截（缺场景行 / 快启无场景信号）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 绿证2：场景词**不再硬编码** —— 用「自定义场景词汇」（答辩/商务/党建党政）的临时包验证会通过
    tmp2 = tempfile.mkdtemp(prefix="dualproof_custom_scene_")
    try:
        os.makedirs(os.path.join(tmp2, ".codebuddy-plugin"))
        os.makedirs(os.path.join(tmp2, "agents"))
        os.makedirs(os.path.join(tmp2, "references"))
        custom_meta = {
            "name": "custom", "plugin": "custom", "expertType": "team",
            "agentName": "lead", "teamInfo": {"leadAgent": "lead"},
            "quickPrompts": [{"zh": "我要做一份答辩材料"}, {"zh": "b"}, {"zh": "c"}],
        }
        with open(os.path.join(tmp2, ".codebuddy-plugin", "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(custom_meta, f, ensure_ascii=False)
        with open(os.path.join(tmp2, "agents", "lead.md"), "w", encoding="utf-8") as f:
            f.write("# 主理人\n\n"
                    "| 场景 | 触发词 |\n|---|---|\n"
                    "| 答辩 | 答辩、开题 |\n"
                    "| 商务 | 述职、汇报 |\n"
                    "| 党建党政 | 党课、党纪 |\n")
        with open(os.path.join(tmp2, "references", "x.md"), "w", encoding="utf-8") as f:
            f.write("# ref\n")
        assert scenario_gate_ok(tmp2, custom_meta), \
            "scenario_routing: 绿证2 失败（自定义场景词汇的完整包应过 —— 证明场景词由本包自声明推导）"
        print("[OK] dual_proof scenario_routing: 绿证2 通过（自定义场景词汇包，证明未硬编码）")
        # 红证2：同一包 —— 一行变空壳 + 快启不命中任何自声明场景
        with open(os.path.join(tmp2, "agents", "lead.md"), "w", encoding="utf-8") as f:
            f.write("# 主理人\n\n"
                    "| 场景 | 触发词 |\n|---|---|\n"
                    "| 答辩 | 答辩、开题 |\n"
                    "| 商务 |  |\n")
        bad_meta2 = dict(custom_meta)
        bad_meta2["quickPrompts"] = [{"zh": "无关文本"}]
        assert not scenario_gate_ok(tmp2, bad_meta2), \
            "scenario_routing: 红证2 失败（空壳场景行 + 快启无场景信号应被拦）"
        print("[OK] dual_proof scenario_routing: 红证2 拦截（空壳场景行 + 快启无场景信号）")
    finally:
        shutil.rmtree(tmp2, ignore_errors=True)

    # 绿证3：references 位于 skills/<name>/references/ 的 plugin 布局，E 维「记忆与上下文」须认账
    tmp3 = tempfile.mkdtemp(prefix="dualproof_nested_refs_")
    try:
        os.makedirs(os.path.join(tmp3, "skills", "playbook", "references"))
        with open(os.path.join(tmp3, "skills", "playbook", "references", "a.md"), "w", encoding="utf-8") as f:
            f.write("# a\n")
        n_e, e_ev, _ = quality_eval.dim_composition_completeness(tmp3, "plugin", {}, "x")
        assert "记忆与上下文" not in " ".join(e_ev), \
            "composition: 绿证3 失败（skills/<name>/references 布局应被识别为「记忆与上下文」）"
        print("[OK] dual_proof composition: 绿证3 通过（识别 skills/<name>/references 布局）")
        tmp4 = tempfile.mkdtemp(prefix="dualproof_norefs_")
        try:
            _, e_ev4, _ = quality_eval.dim_composition_completeness(tmp4, "plugin", {}, "x")
            assert "记忆与上下文" in " ".join(e_ev4), \
                "composition: 红证3 失败（完全无 references/knowledge 应被拦）"
            print("[OK] dual_proof composition: 红证3 拦截（无 references/knowledge）")
        finally:
            shutil.rmtree(tmp4, ignore_errors=True)
    finally:
        shutil.rmtree(tmp3, ignore_errors=True)
    # P0 视觉红线判据（维度 D）：绿证 = 禁令清单/否定语境不误判；红证 = 真·使用语境必拦
    #   绿证：本条即本包真实写法（"禁止 3D / 卡通 / 二次元 / 营销插画 / 装饰渐变大图"），
    #        否定词与关键词相距远，旧版固定 ±24 窗口会误判，故以此固化为回归用例。
    assert quality_eval.p0_visual_violation(
        "禁止 3D / 卡通 / 二次元 / 营销插画 / 装饰渐变大图。") is False, \
        "p0_visual: 绿证失败（长禁令清单不应被判违规）"
    print("[OK] dual_proof p0_visual: 绿证通过（长禁令清单 / 否定语境不误判）")
    #   红证：真·描述性使用（渐变按钮 + 毛玻璃 + 发光描边）必须被拦
    assert quality_eval.p0_visual_violation(
        "标题栏使用 Indigo 到 Pink 的渐变按钮，卡片加毛玻璃与发光描边。") is True, \
        "p0_visual: 红证失败（非禁止语境使用渐变/毛玻璃/发光应被拦）"
    print("[OK] dual_proof p0_visual: 红证拦截（非禁止语境使用渐变/毛玻璃/发光）")
    # 死链门禁（gates.deadlink_scan）：绿证 = 有效路径引用 / md 链接不误判；红证 = 悬空引用必拦
    tmp5 = tempfile.mkdtemp(prefix="dualproof_deadlink_")
    try:
        os.makedirs(os.path.join(tmp5, "references"))
        os.makedirs(os.path.join(tmp5, "knowledge"))
        with open(os.path.join(tmp5, "knowledge", "b.md"), "w", encoding="utf-8") as f:
            f.write("# b\n")
        with open(os.path.join(tmp5, "references", "a.md"), "w", encoding="utf-8") as f:
            f.write("见 `knowledge/b.md` 与 [文档](knowledge/b.md)。\n")
        _, n_code, broken = gates.deadlink_scan(tmp5)
        assert n_code >= 1, "deadlink: 绿证失败（有效反引号路径引用未被计入）"
        assert not broken, f"deadlink: 绿证失败（有效引用被误判死链）{broken}"
        print("[OK] dual_proof deadlink: 绿证通过（有效路径引用 / md 链接不误判）")
        with open(os.path.join(tmp5, "references", "a.md"), "w", encoding="utf-8") as f:
            f.write("见 `knowledge/missing.md`。\n")
        _, _, broken = gates.deadlink_scan(tmp5)
        assert broken, "deadlink: 红证失败（悬空路径引用应被拦）"
        print("[OK] dual_proof deadlink: 红证拦截（悬空路径引用）")
    finally:
        shutil.rmtree(tmp5, ignore_errors=True)
    # 路径安全门禁（gates.traversal_scan）：绿证 = 相对路径不误判；红证 = 本机绝对路径泄露必拦
    tmp6 = tempfile.mkdtemp(prefix="dualproof_traversal_")
    try:
        with open(os.path.join(tmp6, "a.json"), "w", encoding="utf-8") as f:
            f.write('{"path": "assets/ok.png"}')
        _, hits = gates.traversal_scan(tmp6)
        assert not hits, f"traversal: 绿证失败（相对路径不应命中）{hits}"
        print("[OK] dual_proof traversal: 绿证通过（相对路径不误判）")
        with open(os.path.join(tmp6, "a.json"), "w", encoding="utf-8") as f:
            f.write('{"path": "%s"}' % ("/" + "Users/someone/secret/key.pem"))
        _, hits = gates.traversal_scan(tmp6)
        assert hits, "traversal: 红证失败（本机绝对路径应被拦）"
        print("[OK] dual_proof traversal: 红证拦截（本机绝对路径泄露）")
    finally:
        shutil.rmtree(tmp6, ignore_errors=True)
    # ---- v1.1.0 新增六门禁双证（boundary / touchline / redflag / preflight / orphan / table_pipe）----
    # boundary：绿证 = 边界条目 15 条 + 易混淆正例 1 条；红证 = 条目不足必拦
    tmpB = tempfile.mkdtemp(prefix="dualproof_boundary_")
    try:
        os.makedirs(os.path.join(tmpB, "agents"))
        _write(os.path.join(tmpB, "agents", "agent-architect.md"),
               "# 高构\n\n## 结构化输出\n\n### 边界条目\n"
               + "".join(f"{i}. 边界条目{i}：不改变 plugin.json 的 name 字段\n" for i in range(1, 16))
               + "\n### 易混淆正例\n- 正例：看着像边界实为范围\n")
        assert not gates._boundary_check(tmpB)[2], \
            f"boundary: 绿证失败 {gates._boundary_check(tmpB)[2]}"
        print("[OK] dual_proof boundary: 绿证通过（边界条目 15 条 + 易混淆正例 1 条）")
        _write(os.path.join(tmpB, "agents", "agent-architect.md"),
               "# 高构\n\n## 结构化输出\n\n### 边界条目\n1. 只有一条\n\n### 易混淆正例\n- 正例\n")
        assert gates._boundary_check(tmpB)[2], "boundary: 红证失败（条目不足应 FAIL）"
        print("[OK] dual_proof boundary: 红证拦截（边界条目不足 15）")
    finally:
        shutil.rmtree(tmpB, ignore_errors=True)

    # touchline：绿证 = 上限有到顶动作；红证 = 光有上限无动作必拦
    tmpT = tempfile.mkdtemp(prefix="dualproof_touchline_")
    try:
        os.makedirs(os.path.join(tmpT, "references"))
        os.makedirs(os.path.join(tmpT, "skills", "workbuddy-expert-studio-toolkit"))
        # 夹具须带契约（本团方法论门禁的适用范围判定），否则检查被跳过、红证成假证
        _write(os.path.join(tmpT, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml"),
               "contract_version: \"1.1.0\"\n")
        _write(os.path.join(tmpT, "references", "a.md"),
               "# a\n\n标签固定 3 个，超出则替换旧标签。\n")
        assert not gates._touchline_check(tmpT)[2], \
            f"touchline: 绿证失败 {gates._touchline_check(tmpT)[2]}"
        print("[OK] dual_proof touchline: 绿证通过（数字上限配到顶动作）")
        _write(os.path.join(tmpT, "references", "a.md"), "# a\n\n标签固定 3 个。\n")
        assert gates._touchline_check(tmpT)[2], "touchline: 红证失败（裸上限应 FAIL）"
        print("[OK] dual_proof touchline: 红证拦截（数字上限无到顶动作）")
    finally:
        shutil.rmtree(tmpT, ignore_errors=True)

    # redflag：绿证 = 禁语写死 + 无红旗命中；红证 = 注入凭据样式必拦
    tmpR = tempfile.mkdtemp(prefix="dualproof_redflag_")
    try:
        os.makedirs(os.path.join(tmpR, "agents"))
        os.makedirs(os.path.join(tmpR, "references"))
        _write(os.path.join(tmpR, "agents", "agent-auditor.md"),
               "# 严证\n\n严禁输出「本包安全」「已通过安全检测」。\n")
        _write(os.path.join(tmpR, "references", "clean.md"), "# clean\n\n正常内容。\n")
        assert not gates._redflag_check(tmpR)[2], \
            f"redflag: 绿证失败 {gates._redflag_check(tmpR)[2]}"
        print("[OK] dual_proof redflag: 绿证通过（禁语写死且无红旗命中）")
        _write(os.path.join(tmpR, "references", "dirty.md"),
               "# dirty\n\npassword=Sup3rSecretValue123\n")
        assert gates._redflag_check(tmpR)[2], "redflag: 红证失败（凭据样式应 FAIL）"
        print("[OK] dual_proof redflag: 红证拦截（注入凭据样式）")
    finally:
        shutil.rmtree(tmpR, ignore_errors=True)

    # preflight：绿证 = 真实包 12 项全过；红证 = 移除 settings.json（四方一致缺第四方）必拦。
    #   红证同时证明变异落地：移除前后全包指纹必须变化，否则判「变异未落地」假证失败。
    assert not gates._preflight_check(PKG)[2], \
        f"preflight: 绿证失败（真实包 12 项应全过）{gates._preflight_check(PKG)[2][:3]}"
    print("[OK] dual_proof preflight: 绿证通过（真实包打包前自检 12 项全过）")
    tmpP = tempfile.mkdtemp(prefix="dualproof_preflight_")
    try:
        dst = os.path.join(tmpP, "pkg")
        shutil.copytree(PKG, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        sj = os.path.join(dst, "settings.json")
        assert os.path.exists(sj), "preflight: 红证前置失败——PKG 无 settings.json，绿证前提不成立"
        before = _pkg_fingerprint(dst)
        os.remove(sj)
        after = _pkg_fingerprint(dst)
        assert before != after, "preflight: 红证变异未落地（移除 settings.json 前后指纹不变）"
        pf = gates._preflight_check(dst)[2]
        assert any("four_way_members" in m for m in pf), \
            f"preflight: 红证失败（缺 settings.json 应判四方不一致）{pf[:3]}"
        print("[OK] dual_proof preflight: 红证拦截（移除 settings.json，四方一致缺第四方）")
    finally:
        shutil.rmtree(tmpP, ignore_errors=True)

    # ---- essential_files 收尾封板判据（Fix-3）：绿证 = 真实包 5 件必备件齐全；
    #      红证 = 临时包副本挪走 settings.json 必 FAIL 并列缺失清单（变异前后指纹对比证落地）----
    ok_ef, detail_ef = gates._pf_essential_files_present(PKG, meta)
    assert ok_ef, f"essential_files: 绿证失败（真实包必备件应齐全）{detail_ef}"
    print(f"[OK] dual_proof essential_files: 绿证通过（{detail_ef}）")
    tmpEF = tempfile.mkdtemp(prefix="dualproof_essential_")
    try:
        dst = os.path.join(tmpEF, "pkg")
        shutil.copytree(PKG, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        sj = os.path.join(dst, "settings.json")
        assert os.path.exists(sj), "essential_files: 红证前置失败——PKG 无 settings.json"
        before = _pkg_fingerprint(dst)
        os.remove(sj)
        after = _pkg_fingerprint(dst)
        assert before != after, "essential_files: 红证变异未落地（移除 settings.json 前后指纹不变）"
        ok2, detail2 = gates._pf_essential_files_present(dst, meta)
        assert (not ok2) and "settings.json" in detail2, \
            f"essential_files: 红证失败（挪走 settings.json 应 FAIL 并列缺失清单）{detail2}"
        print(f"[OK] dual_proof essential_files: 红证拦截（{detail2}）")
    finally:
        shutil.rmtree(tmpEF, ignore_errors=True)

    # orphan：绿证 = 分片互引；红证 = 注入无 inbound 引用的分片必拦
    tmpO = tempfile.mkdtemp(prefix="dualproof_orphan_")
    try:
        os.makedirs(os.path.join(tmpO, "references"))
        _write(os.path.join(tmpO, "references", "a.md"), "# a\n\n见 `references/b.md`。\n")
        _write(os.path.join(tmpO, "references", "b.md"), "# b\n\n回见 `references/a.md`。\n")
        assert not gates._orphan_check(tmpO)[2], \
            f"orphan: 绿证失败 {gates._orphan_check(tmpO)[2]}"
        print("[OK] dual_proof orphan: 绿证通过（分片均有 inbound 引用）")
        _write(os.path.join(tmpO, "references", "orphan.md"), "# 无人引用我\n")
        r = gates._orphan_check(tmpO)[2]
        assert any("orphan.md" in m for m in r), f"orphan: 红证失败 {r}"
        print("[OK] dual_proof orphan: 红证拦截（注入未被引用的分片）")
    finally:
        shutil.rmtree(tmpO, ignore_errors=True)

    # table_pipe：绿证 = 三列一致（含转义管道符行）；红证 = 裸管道符撑列必拦
    tmpTB = tempfile.mkdtemp(prefix="dualproof_tablepipe_")
    try:
        os.makedirs(os.path.join(tmpTB, "references"))
        _write(os.path.join(tmpTB, "references", "ok.md"),
               "# ok\n\n| 版本 | 报错原文 | 根因 |\n|---|---|---|\n"
               "| 1.0.2 | 正常 | 无 |\n| 1.0.1 | a \\| b | 无 |\n")
        assert not gates._table_pipe_check(tmpTB)[2], \
            f"table_pipe: 绿证失败 {gates._table_pipe_check(tmpTB)[2]}"
        print("[OK] dual_proof table_pipe: 绿证通过（三列一致，转义管道符不误判）")
        _write(os.path.join(tmpTB, "references", "bad.md"),
               "# bad\n\n| 版本 | 报错原文 | 根因 |\n|---|---|---|\n| 1.0.2 | a | b | 无 |\n")
        r = gates._table_pipe_check(tmpTB)[2]
        assert any("bad.md" in m for m in r), f"table_pipe: 红证失败 {r}"
        print("[OK] dual_proof table_pipe: 红证拦截（单元格裸管道符撑列）")
    finally:
        shutil.rmtree(tmpTB, ignore_errors=True)

    # standard_bind：绿证 = 十条绑定齐且执行体存在；红证 = 绑定断一条（指向不存在的执行体）必拦
    tmpSB = tempfile.mkdtemp(prefix="dualproof_stdbind_")
    try:
        os.makedirs(os.path.join(tmpSB, "knowledge"))
        os.makedirs(os.path.join(tmpSB, "skills", "workbuddy-expert-studio-toolkit"))
        std = "## 5. 合规硬指标清单\n\n" + "".join(f"{i}. 硬指标第{i}条\n" for i in range(1, 11)) + "\n## 6. 其他\n"
        _write(os.path.join(tmpSB, "knowledge", "workbuddy-expert-studio-standards.md"), std)
        names = list(gates._PREFLIGHT_IMPL)[:10]
        good_bind = "standard_binding:\n" + "".join(
            f'  "{i}": {names[i - 1]}\n' for i in range(1, 11))
        _write(os.path.join(tmpSB, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml"),
               good_bind)
        o, _w, f = gates._standard_bind_check(tmpSB)
        assert not f, f"standard_bind: 绿证失败 {f}"
        print("[OK] dual_proof standard_bind: 绿证通过（十条绑定齐且执行体存在）")
        bad_bind = "standard_binding:\n" + "".join(
            f'  "{i}": {names[i - 1]}\n' for i in range(1, 5)) + \
            '  "5": nonexistent_check\n' + "".join(
            f'  "{i}": {names[i - 1]}\n' for i in range(6, 11))
        _write(os.path.join(tmpSB, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml"),
               bad_bind)
        r = gates._standard_bind_check(tmpSB)[2]
        assert any("第 5 条" in m and "不存在" in m for m in r), \
            f"standard_bind: 红证失败（绑定指向不存在的执行体应拦）{r}"
        print("[OK] dual_proof standard_bind: 红证拦截（绑定指向不存在的执行体）")
    finally:
        shutil.rmtree(tmpSB, ignore_errors=True)

    # sandbox_spec：绿证 = 规范齐备（三章节 + 用例 + 放行链路引用）；
    #               红证 = 规范缺失 / 无用例 / 无人引用，三种坏态各自必拦
    tmpSX = tempfile.mkdtemp(prefix="dualproof_sandbox_")
    try:
        os.makedirs(os.path.join(tmpSX, "references"))
        os.makedirs(os.path.join(tmpSX, "skills", "workbuddy-expert-studio-toolkit"))
        os.makedirs(os.path.join(tmpSX, "agents"))
        _write(os.path.join(tmpSX, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml"),
               "contract_version: \"1.0.3\"\n")
        good_spec = ("# 沙箱测试规范\n\n## 隔离边界\n\n隔离要求逐项列出。\n\n"
                     "## 失败判定\n\n情形与判定标准。\n\n## 测试用例\n\n"
                     "| 编号 | 场景 | 输入 | 期望 | 实际 | 结论 |\n|---|---|---|---|---|---|\n"
                     "| T-1 | 目录输入 | 包目录 | 三脚本全过 | 全过 | 通过 |\n")
        _write(os.path.join(tmpSX, "references", "workbuddy-expert-studio-sandbox-test.md"), good_spec)
        _write(os.path.join(tmpSX, "agents", "agent-packager.md"),
               "放行前必读 `references/workbuddy-expert-studio-sandbox-test.md`。\n")
        o, _w, f = gates._sandbox_spec_check(tmpSX)
        assert not f, f"sandbox_spec: 绿证失败 {f}"
        print("[OK] dual_proof sandbox_spec: 绿证通过（规范齐备且放行链路已引用）")
        # 红证一：规范文件缺失
        os.remove(os.path.join(tmpSX, "references", "workbuddy-expert-studio-sandbox-test.md"))
        r = gates._sandbox_spec_check(tmpSX)[2]
        assert any("缺沙箱测试规范文件" in m for m in r), \
            f"sandbox_spec: 红证失败（缺规范文件应拦）{r}"
        print("[OK] dual_proof sandbox_spec: 红证拦截（缺规范文件）")
        # 红证二：规范在但无用例（未落实为用例）
        _write(os.path.join(tmpSX, "references", "workbuddy-expert-studio-sandbox-test.md"), good_spec)
        _write(os.path.join(tmpSX, "references", "workbuddy-expert-studio-sandbox-test.md"),
               good_spec.replace("| T-1 | 目录输入 | 包目录 | 三脚本全过 | 全过 | 通过 |", ""))
        r = gates._sandbox_spec_check(tmpSX)[2]
        assert any("无测试用例记录" in m for m in r), \
            f"sandbox_spec: 红证失败（无用例应拦）{r}"
        print("[OK] dual_proof sandbox_spec: 红证拦截（规范存在但无用例记录）")
        # 红证三：放行链路未引用规范
        _write(os.path.join(tmpSX, "references", "workbuddy-expert-studio-sandbox-test.md"), good_spec)
        _write(os.path.join(tmpSX, "agents", "agent-packager.md"), "打包规范正文（无沙箱引用）。\n")
        r = gates._sandbox_spec_check(tmpSX)[2]
        assert any("放行链路未引用" in m for m in r), \
            f"sandbox_spec: 红证失败（无人引用应拦）{r}"
        print("[OK] dual_proof sandbox_spec: 红证拦截（放行链路未引用规范）")
    finally:
        shutil.rmtree(tmpSX, ignore_errors=True)

    # intake_bind：绿证 = 已吸收项落点齐备；红证 = 落点文件不存在（记了清单没落地）必拦
    tmpIB = tempfile.mkdtemp(prefix="dualproof_intake_")
    try:
        os.makedirs(os.path.join(tmpIB, "references"))
        os.makedirs(os.path.join(tmpIB, "skills", "workbuddy-expert-studio-toolkit"))
        _write(os.path.join(tmpIB, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml"),
               "contract_version: \"1.0.3\"\n")
        _write(os.path.join(tmpIB, "references", "target.md"), "# 目标落点\n\n内容。\n")
        reg_path = os.path.join(tmpIB, "references", "workbuddy-expert-studio-intake-register.md")
        _write(reg_path,
               "# 登记表\n\n"
               "| 来源 | 条目 | 为什么吸收 | 落点文件:章节 | 状态 |\n|---|---|---|---|---|\n"
               "| 某包 | x | y | `references/target.md` 全文 | 已吸收 |\n")
        o, _w, f = gates._intake_bind_check(tmpIB)
        assert not f, f"intake_bind: 绿证失败 {f}"
        print("[OK] dual_proof intake_bind: 绿证通过（已吸收落点齐备）")
        _write(reg_path,
               "# 登记表\n\n"
               "| 来源 | 条目 | 为什么吸收 | 落点文件:章节 | 状态 |\n|---|---|---|---|---|\n"
               "| 某包 | x | y | `references/gone.md` 全文 | 已吸收 |\n")
        r = gates._intake_bind_check(tmpIB)[2]
        assert any("落点文件不存在" in m for m in r), \
            f"intake_bind: 红证失败（落点不存在应拦）{r}"
        print("[OK] dual_proof intake_bind: 红证拦截（已吸收但落点文件不存在）")
    finally:
        shutil.rmtree(tmpIB, ignore_errors=True)

    # intake_chain：绿证 = 七节齐备 + 无幻影 + 状态一致；红证 = 节缺失 / 幻影复核命令 / 状态与判据不符
    tmpIC = tempfile.mkdtemp(prefix="dualproof_intakechain_")
    try:
        os.makedirs(os.path.join(tmpIC, "references"))
        os.makedirs(os.path.join(tmpIC, "skills", "workbuddy-expert-studio-toolkit"))
        _write(os.path.join(tmpIC, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml"),
               "contract_version: \"0.0.0\"\n")  # 版本值不参与 intake_chain 判定（判据只查契约文件存在），用占位串避免与真实版本耦合
        _chain_body = "\n".join(
            f"## {c}、规则{c}\n\n规则文本。\n\n检查项：核对某事。核对方式：阶段 1/9 按本检查项人工对表，本节未设独立判据函数。\n"
            for c in "二三四五六七八")
        chain_good = "# 需求治理审计链\n\n" + _chain_body + "\n## 九、边界\n\n按包内纪律记为部分吸收。\n"
        chain_p = os.path.join(tmpIC, "references", "workbuddy-expert-studio-rnd-requirements-chain.md")
        _write(chain_p, chain_good)
        reg_path = os.path.join(tmpIC, "references", "workbuddy-expert-studio-intake-register.md")
        def _reg(state):
            return ("# 登记表\n\n"
                    "| 来源 | 条目 | 为什么吸收 | 落点文件:章节 | 状态 |\n|---|---|---|---|---|\n"
                    "| 某包 | x | y | `references/workbuddy-expert-studio-rnd-requirements-chain.md` §二–§八 | "
                    + state + " |\n")
        _write(reg_path, _reg("部分吸收"))
        o, _w, f = gates._intake_chain_check(tmpIC)
        assert not f, f"intake_chain: 绿证失败 {f}"
        print("[OK] dual_proof intake_chain: 绿证通过（七节齐备、无幻影、状态一致）")
        # 红证一：节缺失（§四标题被改）
        _write(chain_p, chain_good.replace("## 四、规则四", "## 四号、规则四"))
        r = gates._intake_chain_check(tmpIC)[2]
        assert any("审计链节缺失" in m for m in r), \
            f"intake_chain: 红证失败（节缺失应拦）{r}"
        print("[OK] dual_proof intake_chain: 红证拦截（§四节缺失）")
        # 红证二：幻影复核命令（§三注入自称门禁核对格式）
        _write(chain_p, chain_good.replace(
            "## 三、规则三",
            "## 三、规则三\n\n复核命令 `python3 scripts/verify.py` 查 `reasoning` 关联门禁输出。"))
        r = gates._intake_chain_check(tmpIC)[2]
        assert any("幻影复核命令" in m or "幻影格式" in m for m in r), \
            f"intake_chain: 红证失败（幻影复核命令应拦）{r}"
        print("[OK] dual_proof intake_chain: 红证拦截（幻影复核命令格式）")
        # 红证二之二：幻影复核命令变体（全角括号等 ≤4 字符间隔的绕过形态）
        _write(chain_p, chain_good.replace(
            "## 三、规则三",
            "## 三、规则三\n\n复核命令（python3 scripts/verify.py 查 `reasoning` 关联门禁输出）。"))
        r = gates._intake_chain_check(tmpIC)[2]
        assert any("幻影复核命令" in m or "幻影格式" in m for m in r), \
            f"intake_chain: 红证失败（幻影变体应拦）{r}"
        print("[OK] dual_proof intake_chain: 红证拦截（幻影复核命令变体）")
        # 红证三：状态与判据不符（登记改「已吸收」但 _intake_rule_check 判据真身不存在）
        _write(chain_p, chain_good)
        _write(reg_path, _reg("已吸收"))
        r = gates._intake_chain_check(tmpIC)[2]
        assert any("_intake_rule_check" in m for m in r), \
            f"intake_chain: 红证失败（已吸收无判据真身应拦）{r}"
        print("[OK] dual_proof intake_chain: 红证拦截（已吸收但判据真身不存在）")
    finally:
        shutil.rmtree(tmpIC, ignore_errors=True)

    # changelog_style：绿证 = 条目三态开头且版本标题单调；红证 = 句尾带句号 / 版本号倒序 / 与清单不符
    tmpCL = tempfile.mkdtemp(prefix="dualproof_changelog_")
    try:
        os.makedirs(os.path.join(tmpCL, "skills", "workbuddy-expert-studio-toolkit"))
        os.makedirs(os.path.join(tmpCL, ".codebuddy-plugin"))
        _write(os.path.join(tmpCL, "skills", "workbuddy-expert-studio-toolkit", "contract.yaml"),
               "contract_version: \"1.0.3\"\n")
        _write(os.path.join(tmpCL, ".codebuddy-plugin", "plugin.json"),
               '{"name": "x", "version": "1.0.3"}\n')
        cl_path = os.path.join(tmpCL, "CHANGELOG.md")
        # 用 chr(0x1F680) 运行时拼接版本标题尾符，避免本源码文件含 emoji 字面量自伤 G004；
        # 产物字符串仍与 gates._changelog_style_check 的合规正则一致（绿红语义不变）
        _ROCKET = chr(0x1F680)
        good_cl = (f"# 更新日志\n\n## 1.0.3 版本发布 {_ROCKET}(2026-10-25)\n\n"
                   f"- 新增某功能：带来某好处\n"
                   f"- 优化某处：某改进\n\n## 1.0.2 版本发布 {_ROCKET}(2026-10-11)\n\n"
                   f"- 修复某缺陷：某效果\n")
        _write(cl_path, good_cl)
        o, _w, f = gates._changelog_style_check(tmpCL)
        assert not f, f"changelog_style: 绿证失败 {f}"
        print("[OK] dual_proof changelog_style: 绿证通过（条目体例合规、版本单调）")
        # 红证一：条目句尾带句号
        _write(cl_path, good_cl.replace("- 新增某功能：带来某好处", "- 新增某功能：带来某好处。"))
        r = gates._changelog_style_check(tmpCL)[2]
        assert any("句尾带句号" in m for m in r), \
            f"changelog_style: 红证失败（句尾句号应拦）{r}"
        print("[OK] dual_proof changelog_style: 红证拦截（条目句尾带句号）")
        # 红证二：最新版本标题与清单 version 不一致
        _write(cl_path, good_cl.replace("## 1.0.3 版本发布", "## 9.9.9 版本发布"))
        r = gates._changelog_style_check(tmpCL)[2]
        assert any("!= 清单 version" in m for m in r), \
            f"changelog_style: 红证失败（版本不一致应拦）{r}"
        print("[OK] dual_proof changelog_style: 红证拦截（版本标题与清单不一致）")
        # 红证三：版本号倒序
        _write(cl_path, (f"# 更新日志\n\n## 1.0.2 版本发布 {_ROCKET}(2026-10-11)\n\n"
                         f"- 修复某缺陷：某效果\n\n## 1.0.3 版本发布 {_ROCKET}(2026-10-25)\n\n"
                         f"- 新增某功能：带来某好处\n"))
        r = gates._changelog_style_check(tmpCL)[2]
        assert any("非单调递减" in m or "!= 清单 version" in m for m in r), \
            f"changelog_style: 红证失败（版本倒序应拦）{r}"
        print("[OK] dual_proof changelog_style: 红证拦截（版本号倒序）")
        # 红证四：条目逐字重复（一条一事 / 去重判据）
        _dup_cl = (f"# 更新日志\n\n## 1.0.3 版本发布 {_ROCKET}(2026-10-25)\n\n"
                   f"- 新增某功能：带来某好处\n"
                   f"- 新增某功能：带来某好处\n")
        _write(cl_path, _dup_cl)
        r = gates._changelog_style_check(tmpCL)[2]
        assert any("条目逐字重复" in m for m in r), \
            f"changelog_style: 红证失败（条目逐字重复应拦）{r}"
        print("[OK] dual_proof changelog_style: 红证拦截（条目逐字重复）")
    finally:
        shutil.rmtree(tmpCL, ignore_errors=True)

    print("[OK] dual_proof: 门禁绿红双证通过（好输入过 / 坏输入拦）")
    _late_scenarios()  # M1-M4 追加场景（P0 落地）：新门禁 + 新脚本的绿红双证
    return 0


if __name__ == "__main__":
    sys.exit(main())

