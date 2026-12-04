# 开放路线李克特评分与专家评定

## 当前交付 · 2026-12-04 批复后 R1 候选稿

请先读第 1 份说明。**这一页是目录，所有现阶段要核对的文件都在同一分支。**

| 文件 | 内容 |
|---|---|
| [01 给师兄的改稿说明和回复清单](post-approval/01_NOTE_AND_REPLY_CHECKLIST.md) | 已完成的修改，以及请逐项回复的文件、外审进度和时间 |
| [02 开放路线及五维计分规则](post-approval/02_OPEN_ROUTE_AND_FIVE_DIMENSION_RULES.md) | 开放路线补充条款、独立 D2 附录、五维计分与双评规则 |
| [03 专家填写表和证据字段](post-approval/03_EXPERT_SCORECARD_AND_FACT_SHEET.md) | 批复后的空白评分表、机器事实单字段、练习样例选取 |
| [04 校准统计草案](post-approval/04_CALIBRATION_PLAN.md) | 两人各评 42 份校准答卷的一致性与分歧率登记草案 |
| [05 完整候选稿补丁](post-approval/05_APPLY_TO_FROZEN_RUBRIC.patch) | 师兄可用手头的冻结正文重建与本地一致的完整候选稿 |

本批对所有系统统一评五项，报告 75 分制原分及百分制换算分。两人独立完成同一批正式答卷，分歧单列并保留原分。当前可核对本轮修改，实际开评以前还要按批复确认规则、证据、答卷和人员。

### 如需在本地合成完整量表

从原渠道取 12 月 2 日冻结正文，校验 SHA256 为 `8473d77510fdb8bf2a63fe23b606ee74b8b91137c1b284c85e0bbcf6f1b9024a`。在新目录复制一份名为 `RUBRIC_WORKING_COPY.txt` 的工作副本，并将下载的补丁放在同目录，执行：

```bash
patch -p1 -i 05_APPLY_TO_FROZEN_RUBRIC.patch
```

合成后的工作副本 SHA256 应为 `03503213225941b5bf5738b05a65c9b5362089f0a9b1836fd7f92ed1619c1efd`。对照阅读可直接打开 [02 补充规则](post-approval/02_OPEN_ROUTE_AND_FIVE_DIMENSION_RULES.md)。已冻结正文继续从原有内部渠道取得。

## 历史资料 · 批复前讨论稿

[原说明](01_NOTE_TO_COLLABORATOR.md)、[原任务书](02_EXPERT_EVALUATION_PLAN_R1.md)、[原规则草案](03_OPEN_ROUTE_RUBRIC_DRAFT.md)、[原评分表](04_EXPERT_SCORECARD_AND_CALIBRATION.md) 和 [原申请草稿](05_REQUEST_FOR_EXPERT_EVALUATION_DRAFT.md) 留作对照。执行内容以本页“当前交付”为准。
