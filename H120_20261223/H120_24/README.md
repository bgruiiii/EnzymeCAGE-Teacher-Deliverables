# H120 双模型 24 份工程复验附件

[返回主报告](../README.md) · [24 份逐题中文对照](../H120_24/CASES.md) · [五项验收回执](../ACCEPTANCE.md) · [并行与预算申请](../BUDGET.md)

- [13 份全局等待记录](STOP_13.tsv) 按主链状态分类，含 7 份用满展开预算、2 份提案超时、4 份主动弃答。末列可定位答卷。保留原始空值，千问 055 采用已核准补验版。主链外节点数不等于展开次数。
- [原答卷清单](sealed/MANIFEST.tsv) 中的文件名以 sealed 为起点。24 份入选 answer_v2.json、完成记录和双校验文件均逐字节保留。原 SHA256SUMS 在 sealed 内。未入选尝试不计入答卷。
- [24 份耗时与状态](AUDIT_24.tsv) 与 [S1 两轮对照](S1_COST_COMPARE_SELECTED.tsv) 的统计范围不同。前者采用入选 S1 和含补试 S2，后者列出最初版本及修正版。S2 仅统计已记录请求时间。STEP_AUDIT.tsv 中 attempt2 不能用于判定是否发出过补试，千问 012 一步两次超时。
- [评分总表](SMOKE_SCORE_TABLE.tsv) 和 [逐份评分](SMOKE_PER_CASE.tsv) 沿用原版封存结果，未按对照结果回选或重算。
- [候选规则对照](POOL.md) 及 [125 步明细](compare.tsv)。本附件只含双模型，Kimi 专项单列。
