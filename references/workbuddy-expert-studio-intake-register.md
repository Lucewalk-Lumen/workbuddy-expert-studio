> 来源：本团工程实践蒸馏 · v1.1.1
> 固化时间：2026-10-25

# 吸收登记表（外来知识入包的唯一登记口）

> 定位：**吸收纪律的落点载体**——`reasoning.md §十一` 要求「来源 + 为什么吸收 + 落点」登记表随产出留痕，本文是该登记表的格式与填写规则。与 `pitfalls.md`（坑位库，讲易犯什么错）互补：本文管「新知识进来怎么记」，坑位库管「出去时别踩什么」。
> 责任人：**史衡**（阶段 9 沉淀岗）登记；**严证**（阶段 5）对表抽查；**齐衡**对未登记的吸收行使退回权。
> 借鉴：形态取自 universal-mentor 包《knowledge-base-index.md》的「文件｜内容｜来源」三列映射表，并按本团需要扩为五列（加「为什么吸收」与「状态」两列，防「记了清单没记理由」）。

## 一、登记规则（硬纪律）

1. **不登记 = 违规吸收**：任何外来资料（专家包、标准、网页、用户粘贴）的内容进包前必须先登记；未登记而写入产出的，严证对表判红、退回补登记后重走该阶段。
2. **一进一登**：每次吸收动作对应一行；拆条登记（一条外来资料拆成多个条目时逐条登记，状态各自独立）。
3. **落点必可指**：「落点文件:章节」列写到能直接打开定位的粒度（`references/x.md §三`），写「全文」「多处」判缺项。
4. **状态三态**：`已吸收`（已写入落点）/ `部分吸收`（仅摘录未落判据）/ `仅登记不吸收`（评审后显式丢弃，必须写丢弃理由）。
5. **变更可回溯**：落点改动或吸收被撤销时，改状态不删行——删行即断历史。

## 二、登记表格式（每次吸收产出随附）

| 来源（包/文档/URL） | 条目（吸收什么） | 为什么吸收 | 落点文件:章节 | 状态 |
|---|---|---|---|---|
| workbuddy-universal-mentor《knowledge-freshness-guide.md》 | 知识截止 + 易过期点清单 + L1/L2/L3 三级响应 | 补「知识会不会过期、过期怎么答」的纪律 | `references/workbuddy-expert-studio-knowledge-freshness.md` 全文 | 已吸收 |
| workbuddy-omni-team《platform-upload-rules.md》§5 | 三案平台驳回实录（报错原文 + 根因） | 打包前对照防复踩 | `references/平台驳回实录.md` §一 | 已吸收 |
| workbuddy-omni-team 知识萃取岗职责 | 外源资料 → 应吸收清单 → 入库并落映射 | 本团不设专职，职责挂史衡 | `agents/agent-release-chronicler.md`「外部知识入库」节 | 已吸收 |
| workbuddy-omni-team listing-coach（上架变现） | — | 与做包主域无关，显式丢弃 | — | 仅登记不吸收（防主域漂移） |
| 本团 1.0.3 上线前审查结论（实测证据） | 强制沙箱测试的执行方式、隔离边界、失败判定与用例集 | 上线前必须先在隔离沙箱跑通三道校验，把「先试后传」从口头纪律变成可复跑机制 | `references/workbuddy-expert-studio-sandbox-test.md` 全文 | 已吸收 |
| 本团 1.0.3 上线前审查结论（实测计数） | 8 组概念的术语收敛：主术语 + 允许的区分性用法 + 已废弃别名 | 同一概念多种说法并存（实测 20 余种）会让读者逐篇猜义、脚本与文档对不上口径 | `references/workbuddy-expert-studio-terminology.md` 全文 | 已吸收 |
| rnd-requirements-management-expert（研发需求管理专家，八个技能） | 评分模型口径、情景排序、指标八要素、需求双向追踪、验收五态、结构化字段、基线冻结清单 | 补需求受理到验收的可审计链，且只取离线可落地的套件级规则 | `references/workbuddy-expert-studio-rnd-requirements-chain.md` §二–§八 | 部分吸收 |

## 二之二、借鉴内容的落地方式（新增内容如何落地）

外来内容「登记了」不等于「落地了」。本节定**三条硬规则**，违反任一条即按未落地处置：

1. **先登记，后落地**：任何外来内容进包前先在第二节登记一行（来源 + 吸收什么 + 为什么吸收 + 落点文件:章节 + 状态）。未登记直接写进产出的，属违规吸收，严证对表判红并退回补登记。
2. **落点必须可执行**：落点不能只是一段文字，必须落到**可执行载体**三者之一——
   - 判据类 → 写进 `skills/workbuddy-expert-studio-toolkit/contract.yaml`（阈值与规则真源），并有对应门禁函数；
   - 纪律类 → 写进对应成员卡（谁在什么阶段做什么），并进入该阶段的出口 gate；
   - 格式类 → 写进 `references/` 下的独立文献，并被至少一处引用（否则孤儿门禁判红）。
   **只写进文档正文、没有载体的，记为「部分吸收」**，不记「已吸收」。
3. **每条借鉴项须有对应检查项**：已吸收项必须能被某个门禁或核对命令验证；无法验证的，降级为「仅登记不吸收」。换句话说——**没有检查项的借鉴，是许愿不是吸收**。

## 二之三、落地方式对照表（借鉴项 → 载体 → 检查项 → 复核命令）

| 借鉴项 | 落地载体（文件:章节） | 对应门禁 / 检查项 | 复核命令 |
|---|---|---|---|
| 知识时效三级响应 | `references/workbuddy-expert-studio-knowledge-freshness.md` 全文 | 死链门禁（文件存在且被引用）+ 孤儿门禁（有 inbound 引用） | `python3 scripts/gates.py` → 查 `deadlink` 与 `orphan` 两项 |
| 平台驳回实录三列格式 | `references/平台驳回实录.md` §一 | 表格裸管道符门禁（`table_pipe`） | `python3 scripts/gates.py` → 查 `table_pipe` 项 |
| 外源资料入库职责 | `agents/agent-release-chronicler.md`「外部知识入库」节 | 吸收登记纪律（人工对表）+ `intake_bind` 门禁 | `python3 scripts/gates.py` → 查 `intake_bind` 项 |
| 强制沙箱测试规范 | `references/workbuddy-expert-studio-sandbox-test.md` 全文 | `sandbox_spec` 门禁（规范存在 + 三章节 + 用例 + 放行链路引用） | `python3 scripts/gates.py` → 查 `sandbox_spec` 项 |
| 术语收敛 | `references/workbuddy-expert-studio-terminology.md` 全文 | 死链 + 孤儿门禁（文件与引用） | `python3 scripts/gates.py` → 查 `deadlink` 与 `orphan` 项 |
| 放行判据（zip 必检） | `scripts/verify.py` 的 `--release` 开关 | `verify.py --release` 缺 zip 直接判 FAIL；`dual_proof` 有对应红证场景 | `python3 scripts/verify.py --release` → 期望 exit 2 |
| 更新日志体例 | `CHANGELOG.md`「撰写范式」节 | `changelog_style` 门禁（三态前缀 + 无句尾句号 + 版本单调且与清单一致） | `python3 scripts/gates.py` → 查 `changelog_style` 项 |
| 上架变现类能力（listing-coach） | — | 主域漂移判据（人工评审） | 登记表第二节状态列须为「仅登记不吸收」 |

## 三、与既有机制的边界

| 机制 | 管什么 | 与本文关系 |
|---|---|---|
| `reasoning.md §十一 吸收完整性与准入` | 吸收前的准入三问与四步流程 | 纪律来源；本文是其登记载体 |
| `knowledge/知识地图.md` | 全库位置索引 | 吸收完成后，落点文件进知识地图一轮登记 |
| `scripts/gates.py` 的 `orphan` 门禁 | 落点文件是否被引用 | 登记表写了落点却无文件 → 死链门禁会红 |
| `knowledge/workbuddy-expert-studio-standards.md` §6 | 标准漂移处理 | 标准快照的更新走 sync_standards，不走本文（那是上游同步不是吸收） |
