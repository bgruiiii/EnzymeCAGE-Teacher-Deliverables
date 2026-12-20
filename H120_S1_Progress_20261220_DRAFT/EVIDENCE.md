# 证据与复核入口

本包用于给黄老师和弓赛复核阶段问题。README.md 为正文，数据源来自原始题面或本轮已有产物。未包含临时收件箱 depending.md、API 密钥、生产凭据或测试集参考答案。

| 需要核实的结论 | 主要证据 | 复核范围 |
|---|---|---|
| 24 份路径身份及停止状态 | data/STATUS_24.tsv，evidence/raw/runs/<model>/<case>/run_identity.json、pathway_report.json | DeepSeek 034 复用第三次救援，其余有原 state.json、ready.json |
| 238 次请求是否带路线 | data/CALL_CHECK_24.tsv，evidence/raw/runs/*/*/results/*/prediction_task.json、prediction_call.aN.json | 按锁定序列化规则重建 request_hash，与原始发出记录比对，含超时请求 |
| 结构化检索条件 | 同目录 retrieval.json | 条件字段及原文件 SHA256 的投影，并非完整检索原件 |
| 106、055、034 停止实例 | 两模型对应 pathway.sqlite、pathway_report.json，reports/02/STOP_ANALYSIS.md | 六个 SQLite 是无活动 WAL 的原件字节副本 |
| 下游覆盖 | data/STEP_79.tsv、NO_S2_11.tsv、MISSING_12.tsv，evidence/raw/s2_snapshot/ | 13 份独立答卷与富化输出 |
| 模型间串题去重 | evidence/raw/reports/04/batch_consumer.py、auto_consume.sh | 原消费者仍按 case_id 判断，合成修复另见 ENGINEERING_HANDOFF.md |
| 入口初版效果与缺口 | code_review/entry.log、check_entry.py、patched/、entry_repacked.patch | 四类模拟响应×12题，只检路线和氧条件，无 API |
| 补丁应用 | code_review/entry_repacked.patch 与 code_review/patched/ | 干净 4b8e8a44 副本应用通过并核字节，未接生产 |
| 源码依据 | code_review/locked_4b8e8a44/ | 原入口、路径客户端、全局策略及请求序列化 |
| 来源身份 | evidence/raw/SOURCE_MANIFEST.json | original_bytes 项与源摘要对应，投影记录不称原字节 |

离线运行以下命令。

~~~bash
cd H120_S1_Progress_20261220_DRAFT
python3 verify.py
~~~

脚本只需 Python 标准库，以只读 SQLite 核文件摘要、模型题号配对、238 次请求、六例原始账本和汇总。脚本不执行正式评分，也不重跑 GPU。原 115 对关系的 RDKit 审计由正文与逐题表记录，本脚本对随包六份 SQLite 进一步检查父子身份和产物。

入口测试需要晨羽相同依赖和可应用补丁的独立源码副本。code_review/check_entry.py 保留原程序及环境相对路径，供定位，不是本包根目录即开即用的部署脚本。原题在 evidence/raw/inputs/，应先禁外呼，再加载原版节点并以模拟模型输出验证。虚构终点和自然语言后备缺口在日志中如实保留，第二版尚待交付。

SOURCE_MANIFEST.json 的绝对路径用于溯源，并非本包执行依赖。reports/02 中部分原分析把有正文称为提取成功，或将剥离 II 视作立即修复，均为待纠正的窗口判断。正文以原始日志与协调端验证为准，原回执保留供对照。

STATUS_24 的 s2=PRESENT 只指能找到配对文件，entry_empty=False 也只指有正文。统计单位可能为题、模型题号组合、步骤、请求或记录，以表头和正文分母为准。包内代码供复核，未验收补丁不能直接接入全量。本包尚未形成新版最终准确率结论。

methods/verification.log 为首次复核结果。加入该日志后最终清单多一个文件，以根目录 verify.py 当前输出和 SHA256SUMS 为最终文件计数。
