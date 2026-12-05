---
name: workbuddy-expert-studio-local-trial
description: Trial-before-upload capability for the WorkBuddy 专家开发工坊 (workbuddy-expert-studio) team — copies a candidate package (directory or zip) into a temporary sandbox, runs verify.py / gates.py / dual_proof.py against the sandbox copy, prints an [OK]/[FAIL] summary, and returns an exit code by result. Zero third-party dependencies.
description_zh: WorkBuddy 专家开发工坊的「先试后传」本地试用能力：把候选包（目录或 zip）复制进临时沙箱，对沙箱副本跑官方校验、结构门禁与绿红双证三个脚本，打印 [OK]/[FAIL] 汇总并按结果给退出码，通过再放行。零第三方依赖。
description_en: Local trial (trial-before-upload) capability for the WorkBuddy 专家开发工坊 (workbuddy-expert-studio) team — copies a candidate package (directory or zip) into a temporary sandbox, runs verify.py / gates.py / dual_proof.py against the sandbox copy, prints an [OK]/[FAIL] summary, and returns an exit code by result. Zero third-party dependencies.
version: "1.2.2"
author: Xing Bu
---

# WorkBuddy 专家开发工坊 · 本地试用（Local Trial）

本技能承载「**先试后传**」：打包产物先在临时沙箱里完整跑一遍校验，全绿才进放行——官方校验通过不等于装得上、跑得动，沙箱与生产的差异要暴露在发布前，而不是发布后。步骤挂**阶段 7 验收放行**（史衡），与 `references/workbuddy-expert-studio-pkg-ops.md`「三·补 发布与回滚」的环境分层（沙箱 = 预发、市场目录 = 生产）天然衔接。

> 位置说明（本包脚本布局约定，见 `references/workbuddy-expert-studio-pkg-ops.md`「一·附 脚本布局约定」）：本技能是**技能自带能力脚本**，置 `skills/<skill>/scripts/`；它调用的三个校验脚本是**包级工程脚本**，置包根 `scripts/`，从沙箱副本包根调用。

## 何时调用

- 阶段 7 验收放行前：对 `06-打包/` 产物（目录或 zip）跑一轮完整试用，读数写入「1. 验收清单」。
- 换版本 / 改名重打包后：落位生产前的最后一道自检。
- 任何人怀疑「这包到底能不能过」时：比口头自查可靠，机器跑完给退出码。

## 用法

```bash
python3 skills/workbuddy-expert-studio-local-trial/scripts/local_trial.py <包目录或.zip>
python3 skills/workbuddy-expert-studio-local-trial/scripts/local_trial.py <包目录或.zip> --keep --timeout 600
```

| 参数 | 说明 |
|---|---|
| `target`（位置参数） | 候选包目录或 zip 文件路径 |
| `--keep` | 保留临时沙箱不清理，便于排查 FAIL 项 |
| `--timeout N` | 单个校验脚本的超时秒数（默认 300） |

脚本动作序列：复制 / 解包到临时沙箱（**绝不触碰源包与生产目录**）→ 对沙箱副本依次跑 `scripts/verify.py --zip <沙箱 zip>`、`scripts/gates.py <沙箱包根>`、`scripts/dual_proof.py` → 逐项打印 `[OK]` / `[FAIL]` 与退出码 → 末尾给汇总行与总退出码。

## 判读口径

| 退出码 | 含义 | 处置 |
|---|---|---|
| 0 | 三脚本全 OK | 可进入放行裁决 |
| 1 | 有脚本 FAIL（含仅 WARN 的 exit 1） | 不得放行；按对应阶段回修后重跑 |
| 2 | 用法 / 输入错误（路径不存在、三脚本缺失等） | 修正调用方式，不算试用结论 |

- `verify.py` 一律显式传 `--zip`：无 `--zip` 时它固定 exit 1（WARN「zip: 未提供」，属预期行为），不传等于自带一条 FAIL；脚本内部会先把沙箱副本打成 zip 再传。
- 退出码口径从严：**仅 WARN 也算未过**（放行口径是 exit 0），汇总行会标出是 FAIL 还是仅 WARN。
- 输出为纯文本 `[OK]` / `[FAIL]` 标记，无 emoji，可直接粘进验收清单。

## 边界与注意

- **沙箱隔离是硬约束**：所有校验只对临时沙箱副本跑；源包只读，市场目录（生产）不写一字。
- 试用通过 ≠ 放行：最终放行决定权在主理人，本技能只出机器读数（对应 Go/No-Go 条件表中的「本地试用」行）。
- 沙箱默认建在系统临时目录，跑完即删；要留证据用 `--keep`，并在验收清单里记沙箱路径。
- 三脚本任一缺失（例如被裁剪的包）按 FAIL 报出并指明缺哪个，不静默跳过。
