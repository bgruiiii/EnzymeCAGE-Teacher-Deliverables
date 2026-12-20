# HANDOFF｜S1 入口增强版（本地 A）— 首屏

run_id：`H120_M5_20261217/S1_FOCUS_20261219/A_S1_ENTRY/20261220T083231Z` ｜ 2026-12-20 ｜ 本地 A
依据：`S1_FOCUS_20261219/WINDOW_PLAN.md` 本地 A 段。严格基于锁定 **4b8e8a44**（`/home/a/.cache/EnzymeCAGE/depending/4b8e8a442f39d37fd914f355e4bff1ef6cc3e88f`）开发独立最小补丁。
**保留黄老师大模型理解节点；仅离线 CPU；零新增 API/模型调用/联网/远端；未改生产/搜索/终点逻辑/预算；未读参考答案/评分数据；无 case_id 特判。**

## 首屏｜交付与结论
1. **独立最小补丁**（`s1_entry.patch`，16349 字节，4 文件）：
   - 新增 `src/pathway_v43/intake/face_header.py`（184 行，纯函数）：**仅解析「# 任务」任务头** key:value 块（到题目/回答要求/空行即停，**不扫模板/示例/枚举**）；提取「路线范围」原样路线名＋「氧条件」（**含 mixed 与未指定**）；`enhance_with_face` 做明示字段权威化＋LLM 冲突校验＋字段来源记录。
   - `orchestrator_node.py`（+19 行）：确定性提取改用任务头（修复**「路线范围」标签漏匹配**＋**氧仅 aerobic/anaerobic 无 mixed**＋**扫全文模板**）；合并后调 `enhance_with_face`；**去除氧未指定时注入题面外 "unknown"**（line 301）；evidence 记录字段来源/冲突；INTENT prompt 氧选项加 mixed。**LLM 节点（call_dashscope＋validate_and_degrade）保留不动**。
   - `constraints.py`（+1 行）：`OxygenCondition` 加 `MIXED="mixed"`（013 mixed 必需，仅 schema）。
   - `extractor.py`（1 行）：抽取 prompt 氧选项加 mixed。
   - **未触** `workflow/nodes.py`（搜索/停止/预算）、`dispatcher.py`（路由）、终点提取逻辑（`_ROUTE_TO_ENDPOINT_RE` 等原样）。
2. **离线测试（全过）**：
   - `TEST_FACE_HEADER.json`：**67 项全过**（12 真实题面解析＋合成 LLM 空响应/正确/冲突/截断/mixed/未指定/模板枚举不泄漏/无 case_id 特判）。
   - `TEST_INTEGRATION.json`：**44 项全过**（桩 src 依赖＋脚本化 call_dashscope；12 题确定性提取＋MIXED schema 接受＋orchestrator 端到端空/正确/冲突/截断/mixed/未指定；**未指定氧=null 非 unknown**；来源/冲突入 evidence）。
   - **合成 LLM 响应均已标注 SYNTHETIC，非真实重放**（原始模型响应未全保存本地；真实运行记录在 /usrdata 协调端，基线取协调端 `call_check.tsv`）。
3. **逐题差异**（`PER_QUESTION_DIFF.tsv`，12 题×双模型基线 vs 增强）：
   - **DeepSeek 12 题 route_in_calls 全 0**（intake_content=0 空响应/length 截断）→ 增强从题面「路线范围」补齐路线名（12/12）。
   - **Qwen 012/013 检索缺完整路线名**（route_in_retrievals=0）→ 题面补齐。
   - **013 mixed**（兼性）原 oxygen_in_calls=0（枚举无 mixed）→ 现 mixed 正确传递。
   - **106/034/055/044 氧未指定**（null（未指定））→ 增强氧=null，**移除题面外 "unknown" 注入**，不补猜。
4. **conditions 题面外信息审计**（`evidence/CONDITIONS_AUDIT.json`）：增强 conditions 仅含题面明示路线名/氧＋由题面路线名「to X」派生的 target_endpoint（**终点逻辑未改**）；**未增添答案/步数/已知产物/外部路线知识**。**055 target_endpoint 含 "II" 后缀**系既有终点解析artifact（本补丁未改终点逻辑），已标注交晨羽02 停止原因分析。

## 能否进入小范围真机验证｜结论
**可以进入小范围真机验证（READY_FOR_SMALL_SCALE_REAL_MACHINE）**。入口逻辑已离线全过（face_header 67＋集成 44），补丁最小且保留 LLM 节点、不改搜索/终点/预算、无题面外信息。建议：在批准 12 题×双模型（DeepSeek V4.1 Flash／千问 3.8 Max）小范围真机跑，确认 conditions 实际携带正确路线名/氧（含 013 mixed、未指定=null），并核下游对 null 氧的处理；通过后再全量。**真机启动属晨羽02 窗（凭据/可执行配置），本窗未启动、未调模型。**

## 待确认 / 边界
- 原始 LLM intake 响应未全保存本地 → 离线用合成响应验证代码逻辑（已标注），**不声称真实重放**；真实重放待 02 真机。
- 氧未指定 null（替代旧 "unknown"）：下游搜索逻辑未改，但接收值由 "unknown"→null，建议真机核下游 null 氧行为。
- 055 "II" 终点artifact：既有终点逻辑（未改），交 02。
- 纯字段直读版（绕过 LLM）留作以后独立方案，**本轮未接入**。

## 证据/脚本
`s1_entry.patch`、`baseline/`（4 原件）、`patched/`（4 改件含新 face_header）、`PER_QUESTION_DIFF.tsv`、`evidence/{TEST_FACE_HEADER, TEST_INTEGRATION, CONDITIONS_AUDIT}.json`、`scripts/`（face_header 测试＋集成测试＋逐题差异＋补丁生成）、`APPLY.md`。

## 合规
仅离线 CPU；零新增 API/模型调用/联网/远端/发布；未改生产/冻结/搜索/终点/预算；未读参考答案/评分数据；无 case_id 特判；保留 LLM 理解节点；合成测试标注非真实重放。
