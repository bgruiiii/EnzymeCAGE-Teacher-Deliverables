# 附件与原件索引

返回 [主报告](README.md)。本目录供课题组内部审计，建议放在有访问控制的仓库。无需登录晨宇即可查看主要结论和复算小样本；以下节点路径供有权限的老师抽查原件，不包含凭据。路径是取证时位置，并非当前线上部署声明。

## 验收依据

以黄老师 2026-12-09 后发《同步酶排序器方案B选型与切换说明》§2.2、§2.3 为准，早先《回复-679与陈浩然-旧3B审计与H120》只作背景。后发说明要求：

> 确认 S1（720 份）无调用排序器；补交 H120 720 S1 总账与 Qwen S2 历史 SHA。

> 在 `r3_gf_unified.py` 挂载 `新 3B-S10` 五 seed checkpoint，**复核口袋行序对齐**并出小样本自检回执。

后发说明同时要求收口历史失败项、晨宇挂真实 C8 库做一次 smoke、同步 Fig.4 四项消融清单及排期。原文未规定压缩格式；全量七维答卷及其 SHA 是获批执行后的交付，不在本包。旧权重、完整序列、预测库、盲评卷及账号信息均不随包分发。

## 怎么核对

在本目录用 Python 3.9 或以上运行 `python3 verify.py`，只读、离线、无需第三方库。也可在 Linux 运行 `sha256sum -c SHA256SUMS`。直接在网页阅读 README 不需要运行程序。若只下载了单个文件，校验时需保留整个目录结构。不要通过表格软件另存后再比原文件哈希。

| 附件 | 内容及性质 |
|---|---|
| [S1_720_MASTER_LEDGER.tsv](evidence/S1_720_MASTER_LEDGER.tsv) | 12 月 8 日取回的晨宇原件，逐字节保留，原件 SHA 见下表。历史字段 asset_handed 不是今天的资产状态。 |
| [S1_current_720.tsv](evidence/S1_current_720.tsv) | R5 当前源按模型、题号列出 manifest 和 payload 摘要；最后两列仅对303个未到终点题位关联12月5日师兄历史回表。NOT_IN_OLD_342_TABLE 表示旧表未列，不是未审核判定。 |
| [Qwen_history.tsv](evidence/Qwen_history.tsv) | 旧逐步账精选列。667 行＝655 个当前步骤＋12 个退出步骤。result_sha256 是原结果文件字节哈希；196 个未尝试及1个空目录无结果可验，空值非丢件。payload_drift 记录当时与当前对照，不以仅同名步骤认作同一版本。 |
| [Qwen_receipt.json](evidence/Qwen_receipt.json) | 12 月历史取证及原启动、停止回执摘录。remote_and_local 指当时远端与本地摘要一致，local_copy 指现存取回副本的摘要。 |
| [S10_input_20.tsv](evidence/S10_input_20.tsv) | 每个样本酶对应多少步真实数据读取、是否仅测读取器、行数及重排。原七项记录原张量哈希，新增十三项记录源文件哈希；目标张量另列。不能把文件哈希与张量哈希直接比较。 |
| [S10_receipt.json](evidence/S10_receipt.json) | 本次审核使用的五份已解包权重哈希、候选池与反应摘要、输入保护正反例、步骤级调用数、未评原因及重放差异。 |
| [S10_scores.tsv](evidence/S10_scores.tsv) | 2 步 × 首次/重放 × 12 个候选＝48 行。seed_40 至 seed_44 为原概率，mean 和 rank 为独立重算；第11、12名也按同一规则从全量概率导出。不是正式答卷。 |
| [C8_receipt.json](evidence/C8_receipt.json) | 真实库身份、12 月 10 日组件回执、两版前五对照、12 月 13 日候选查询覆盖与温度栏位核查。reader_test 中 B1_273 和 cache_31 已含在未映射总数内。 |
| [assets.json](evidence/assets.json) · [missing_866.tsv](evidence/missing_866.tsv) | 当前与历史分母分列。缺件表按当前需求，仅列编号、主因和登记状态。结构项 DOWNLOAD_PARSE_FAIL 为原窗口分类，游标仅证暂时异常，不断言解析器出错。 |
| [reaction_25.tsv](evidence/reaction_25.tsv) | 检索拒绝的位置对照。run_log_proven=False 表示没有每个位置的独立检索输入日志，不等同于R5来源未核。 |
| [source_hashes.tsv](evidence/source_hashes.tsv) · [SHA256SUMS](SHA256SUMS) | 前者为整理附件时所读原始证据的哈希，后者为此目录中实际交付文件的哈希。除720原总账外，随包数据是精选列、摘要或复算结果，不冒充原封包。 |

## 晨宇原件地址

下表为文件系统路径，不是网页链接。将根路径与相对路径相接即可定位。

**H120 主运行根（H）**

`/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_five_active_dual_gpu_20261202/run_20261202T120935/`

**资产运行根（A）**

`/usrdata/EnzymeCAGE_data/workspaces/current95_ngpu32g_20261031/huang_h120_window2_gpu_a_assets_20261202/run_20261202T120821Z/`

| 根 | 相对路径 |
|---|---|
| H | `RECOVERY_20261206/S1_ASSET_HANDOFF_R2/WINDOW1/S1_720_MASTER_LEDGER.tsv` |
| H | `GPUB_RANK_RUN_RECEIPT.json`、`GPUB_RANKING_STATUS.json`、`GPUB_RANK_PAUSED_BY_USER.json` |
| H | `ranking/qwen38max/<case>/steps/<step_id>/`，终态看 `step_result.json`，待资产看 `pending_asset_result.json` |
| H | `SCHEME_B_PREFLIGHT_20261209/P2_UNIFIED_PREFLIGHT_20261213T065800Z/`：UNIFIED_MANIFEST.json、UNIFIED_VERIFY.json、AR5_CROSSCHECK.json |
| H | `SCHEME_B_PREFLIGHT_20261209/P2_SCORE_GUARD_20261213T122042Z/`：CPU_GUARD_VERIFY.json、GPU_SCORE_RESULT.json、HANDOFF_TO_03.json、SHA256SUMS |
| H | `SCHEME_B_PREFLIGHT_20261209/P3_C8_20261209T102204Z/r2_bundle/`：pinned_code_rev/ 和 harness/，隔离测试，不是 main |
| A | `SCHEME_B_PREFLIGHT_20261209/P4_ASSET_run_20261202T120821Z/P4_RECOVERY_20261213T070742Z/`：184 项恢复和第041题读回 |
| A | `SCHEME_B_PREFLIGHT_20261209/P4_ASSET_run_20261202T120821Z/P4_CLOSEOUT_20261213T122521Z/`：缺件表、225 份口袋日志索引、25 个反应位置及补充哈希 |
| A | `gap_repair_20261205/`：global_verified_index.json、r5_consume_state.json、asset_completion_summary.json。在线账会变化，以随包快照为准。 |

R5 反应输入：`/usrdata/EnzymeCAGE_data/coordination_handoffs/R5_PUBLISHED_RECEIVE_20261211/CURRENT_CONSUMABLE_QUERY_BINDINGS_R5.tsv`。

C8 冻结根：`/usrdata/EnzymeCAGE_data/data/releases/20260915_microbial_traits_v1/`。查询目录为 `microbial_traits/base/`，来源表为 `enzyme_host_mapping/uid_to_source_keep_bacteria_fungi_archaea.csv`；`microbial_traits/predicted_trait_assets/` 是历史分层结果，不表示运行时自动使用预测。

主审二次统计（如 CURRENT303_VS_FILLED342.tsv、REMOTE_P3_ACTUAL_REPLAY.json、checks.json、results.json 和 temperature.json）保存在协调端审计档案，不要求晨宇有同名文件。
