# H120 核查指南

[返回完整报告](README.md) · [11 月 16 日裸答基线](../2026-11-16_BIOSYSMODB121_Six_Model_Pathway_Enzyme_Hit1/README.md) · [S2 首批执行及权重映射](../H120_S2_Review_20261216/README.md)

## 1. 快速定位

| 要复核的问题 | 文件 | 用法 |
|---|---|---|
| 每个模型是否提升？ | [主表](scores/MAIN_TABLE.tsv)、[720 对结果](scores/PER_QUESTION_PAIRING.tsv)、[置信区间](scores/PAIRED_CI.json) | 用 model、case_id 配对。主表 delta_pp 为百分点，ci_lower/upper 为比例，乘 100 得百分点。 |
| 逐题用了哪些参考主链？ | [121 题范围](scores/REFERENCE_SCOPE_121.tsv)、[任务范围](inputs/TASK_SCOPES.tsv)、[认可路线](inputs/PATH_CATALOG.tsv) | 071 保留但不计分；分支题允许命中任意一条认可主链。 |
| 系统答卷具体写了什么？ | [720 份 JSON 压缩包](data/answers720.zip)、[答卷摘要映射](data/answer_hashes.tsv)、[输入登记](data/task_binding.tsv) | 解压后按 answers/模型键/题号.json 查找；模型键与显示名可由摘要映射对应。 |
| 逐步 EC 是怎么给分的？ | [最终 EC 集合](data/EC_SETS.tsv)、[参考目标与命中](scores/B_PER_GOLD_STEP_EC_DETAIL.tsv)、[缺失影响](scores/EC_MISSING_IMPACT.json) | 前者按生成步骤，后者按参考步骤。用 model、case、pred_step_id 和答案摘要连接，不能简单按行号对齐。 |
| 为什么有 726 项、3,132 行？ | [逐题评分](scores/PER_CASE_726.tsv)、[校验回执](scores/VALIDATION.json) | 6×121 个题位含 6 个 071 空占位。逐目标表含范围外记录，主表须筛 scope_evaluable=True，得到 6×515 行；EC 再筛 ec_reference_scoreable=1。 |
| 是否真有断链？ | [原序产物和所选反应](routes/step_trace.tsv)、[前驱检查](routes/paths720.tsv)、[案例](routes/cases.json) | 用 case_id 和模型定位，再按 parents 取前驱，不能只看前一行。edge_ids 标示失去衔接的显式边。 |
| 反应对了但酶错在哪？ | [逐目标比较](enzyme/steps.tsv)、[按模型汇总](enzyme/summary.tsv)、[池级结论](enzyme/pool292.tsv)、[逐候选记录](enzyme/pool_members.tsv) | 先筛 group=A_only 获得 46 次；再按 model、case_id、target 查看成员，不能只按反应号合并不同模型的池。 |

## 2. 离线复核

下载本仓库并保留基线和本目录的相对位置；修改或查看由读者自行生成的输出时，勿覆盖原件。复核不使用 GPU、不请求 API。运行环境 Python 3.10、RDKit 2026.03.5、NumPy 2.2.6，openpyxl 可选。

```bash
cd H120_Harness_Results_20261217
sha256sum -c SHA256SUMS
python3 verify.py
```

[verify.py](verify.py) 在临时目录解压答卷、加载同仓库旧版 reference，调用[本轮 EC 集合评分程序](methods/compute_hit1_ecset.py)重算 B，对比逐题三个指标；读取 11 月 16 日 A 的逐题结果，核对主表，调用[配对区间代码](methods/paired_ci.py)核对六个区间。每组显示 OK 后才算通过。该复核不重新生成答卷，不复跑数据库检索，也不能由此验证所有候选的生化活性。

- [冻结 120 题清单](evidence/CASES_120.json)；[复核索引](inputs/ANSWERS_726.tsv)；[复核 EC 表](inputs/EC_SETS.tsv)。[COMMON118](inputs/COMMON118.tsv) 是旧评分程序兼容输入，非本轮主表分母。
- **公开副本与实验原件**：为避免暴露服务器目录，压缩包仅将每份答卷来源元数据的内部绝对路径替换为 REDACTED_INTERNAL_PATH。未变动步骤、酶、微生物、性状、证据内容或其他评分字段。原始摘要见 data/answer_hashes.tsv 的 original_sha256，公开副本见 public_sha256。scores 和 data/EC_SETS.tsv 保留实验摘要，inputs 文件改绑公开副本并规范模型显示名供复核。两套摘要对应同一批答卷，不是两次实验。
- **锁定说明**：720 份预生成正文均未发生内容调整；最终以冻结清单和 EC 旁表锁定。因此正文中仍可见生成时的 PREVIEW、UNLOCKED 或 WAIT_PAPER 历史说明，不能据此判断批次是否完成。最终状态以 data/EC_SETS.tsv 为准，已无 WAIT_PAPER；用文件摘要和步骤键查验。单值字段不能容纳多种 EC，多值时正文置空，不表示评分忽略这些编号。
- 前次 R2 结果加 451 项增量构成本批输入。旧 S2 目录中的 451 隔离表是历史基线，不能当成当前仍缺分。没有附带任何凭据、原始外部请求或盲评身份映射。

## 3. 评分和推断

- **整链**：认可路线逐条独立比对。主步骤数相同、顺序和依赖正确、每个目标严格匹配才命中。背景延伸只有在主 steps 以外才不参与比对。严格反应匹配使用冻结程序中的方向、主参与物及结构规范化规则，不手动放宽遗漏、逆向、立体或电荷差异。这是参考命中，不是对所有可行路线的穷尽性判决。
- **单步**：分支参考的目标取去重并集，按每模型 515 步微平均；主程序同时计算的历史宽阈值列不用于本轮主张。
- **EC**：515 步中 374 步具有认可的完整 EC，另 141 步不计 EC。严格反应或唯一底物可构成目标对应；仅靠位置顺序不计。A 使用原答单个编号，B 取第一名 UID 对应的已冻结集合。按四段完整编号比较，集合交集非空记 1；未命中、无编号、无对应均记 0。多个候选、多个参考不能重复计分。不能将该指标解释成纯酶排序准确率。
- **统计**：每模型固定 120 题。对每题整链命中作 B 减 A，以题为单位有放回抽取 120 对，重复 100,000 次，PCG64 随机种子 20261130，取重采样均值的 2.5% 与 97.5% 分位数，线性插值。六组逐组报告，不以六模型合并记录做独立样本显著性推断。

## 4. 评后诊断口径

- [长度表](routes/lengths.tsv)按每题所有认可链判定 equal、long、short、between。all_targets_in_step_matches 是按已有单步匹配筛查是否覆盖至少一条认可链，不等于重新对齐后的整链命中。
- [路径表](routes/paths720.tsv)的 fork 表示同一前驱被多个后续步骤引用。将步骤两侧按分子组分拆开后分别用 RDKit 规范化，用于检查同一显式前驱边原有的产物与底物交集是否消失。此检查不改变作为整体评分的反应。不能从分叉本身推断生化错误。
- [条件比较](enzyme/steps.tsv)只列至少一侧反应严格正确且参考 EC 完整的记录，空白表示该侧不在条件分母。两侧均命中反应时再按同一目标比较。
- pool292.tsv 中 A_only 指在双方反应正确的前提下仅 A 命中 EC，not_A_exact 表示 A 未严格命中该反应。pool_sha 是有序 UID 列表的摘要。pool_members.tsv 的 pool_order 是原池顺序，不是排名。visible_rank 仅有导出前十，空白且未列 unscored 表示已评但名次未知。posthoc_ec_sources 是评后核查的 EC 与来源映射，空对象为缺资料。相同 EC 仅为功能线索，不能用它反写正式首选注释。未发布新的 Top-k 分数。
- [诊断复核脚本](check_diagnostics.py)基于公开的逐步结构、评分明细和候选记录复核主要诊断计数，运行 `python3 check_diagnostics.py`。不重新选路或计算另一套正式成绩。
