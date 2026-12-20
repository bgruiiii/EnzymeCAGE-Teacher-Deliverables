# S1 停止原因分析｜晨羽02（S1_FOCUS_20261219）

> 范围：只执行 WINDOW_PLAN「晨羽02｜查停止原因」。接着旧结果做，**不重跑、无付费调用、无 GPU、不读参考答案**。
> 方法：仅用原始题面（`SMOKE12_20261218_DS_QWEN/inputs/<case>.json` 的 query）+ 运行产物（`state.json`/`result.json`、`report/pathway.json`、`results/*/retrieval.json`+`prediction_task.json`+`prediction_response.*.json`）+ 锁定源码（commit 4b8e8a44，legacy_v43）。
> 基线：协调端 `call_check.tsv`（238 次请求摘要已按锁定 `workflow/nodes.py` 重算一致、hash 全 OK）——**不重复全量核验**，本文在其上做停止原因因果分析。
> 源码根 **SRC** = `…/return/20261218T021021Z/M5_src_isolated/src`。DeepSeek 034 取旧第三次救援样例 `attempt_3/result.json`（单列，不计新增）。

## 0. 三个层次（务必分开，不能混判）

| 层次 | 字段 | 含义 |
|---|---|---|
| **整棵搜索树** | `pathway_result.stop_reason` + `budget.used_expansions`/`counts.frontier` | 全局为何停（completed / awaiting_prediction / budget_exhausted） |
| **单条分支** | 导出链末步 `terminal_status_reason`（leaf_reason） | 选中叶自身的终止态（target_endpoint_reached / depth_limit / all_products_rejected / model_abstain / prediction_failed / 空=frontier） |
| **导出选链** | `extraction_meta.selection_rule` + `main_chain_length` | 从 ledger 回溯哪条链、几步（**与参考答案无关**） |

**关键：三层可以不一致。** 全局 `completed` ≠ 答对（可能是 depth_limit / all_products_rejected）；全局 `awaiting_prediction` ≠ 故障（可能主链已达终点，只是兄弟分支未决；或 model_abstain 化学放弃）。

## 1. 停止判定机制（锁定源码，解释因果）

**全局 stop_reason**（`SRC/pathway_v43/domain/policy.py:414-433`）：
```
if any_awaiting and llm_budget_exhausted:        return "budget_exhausted"
if any_awaiting:                                  return "awaiting_prediction"
if used_expansions>=max_expansions and frontier>0: return "budget_exhausted"
return "completed"
```
`any_awaiting` = **任一** path instance 状态为 awaiting_prediction（`workflow/nodes.py:1478-1480`，遍历全部路径）。**到达终点从不强制 completed**：终点门（`nodes.py:183-200`）只把剩余 *frontier* 路径转 deferred（不算 awaiting），但已存在的 awaiting 兄弟分支不受影响、主导全局标签。→ 这正是 034「叶达终点、全局仍等待」的机制。

**终态原因赋值**：
- `target_endpoint_reached:<identity>` / `deferred_after_target_endpoint_reached`（`nodes.py:191-200`）：终点门触发后剩余 frontier 转 deferred；若该 frontier 路径*自身底物*是目标分子记前者，否则记后者。两者均=「因别处已达终点而停止展开」。
- `depth_limit:<d>>=<max>`（`nodes.py:202-207`）：frontier 路径 depth≥max_depth。
- `all_products_rejected`（含 `in_path_cycle:产物回到本路径祖先分子`）（`nodes.py:1450-1466`；`validation/gates.py:161-162`）：验证 n_accepted==0。
- `model_abstain`（`nodes.py:649-651`/`995-1001`）：状态置 **awaiting_prediction**，除非 novel_proposal 且原决策 dead_end 才置 dead_end。→ 规则/类比证据路径上的放弃会停成 awaiting，进而主导全局。
- `prediction_failed:<error_kind>:<msg>`（`nodes.py:652-654`/`719-722`）：如 `timeout:`、`empty_response:`、`atomtool:noop_edit…`。
- `committed_event`（`storage/pathway_store.py:373-377`）：事件提交后父路径置 expanded。

**即停门 + 终点解析**（`tools/pathway_agent_client.py:106-170`；`nodes.py:183-190`）：终点名经 `resolve_target_endpoint_cns` 解析为规范身份集合（显式 SMILES→validate→cn_identity；否则名作 SMILES→小写归一查 `_COMMON_BIOCHEM_ENDPOINTS`（含 `p-cumate`、`2-hydroxypentadienoate:C=CC=C(O)C(=O)O`）→在线 PubChem/ChEBI，异常被吞）。触发条件是**已提交路径（depth≥1、有 event）的 substrate_identity ∈ target_endpoint_cns**（规范身份成员判断，非名字匹配）。**名字解析不出 → 集合为空 → `if svc.target_endpoint_cns:` 门为 False → 永不触发 target_endpoint_reached，且无警告。**

**导出选链**（`tools/pathway_agent_client.py:172-393`，docstring「确定性，100% 与参考答案无关…零金标接触」，仅读 `pathway.sqlite`）：
- 有 `target_hits`（底物∈target_cns 或 reason 以 `target_endpoint_reached:` 开头）→ `min(depth升, 累积product_position升, seq升)` → **target_endpoint_shortest_primary_chain**（到终点最短主链）。
- 否则真叶（已提交、无已提交子）→ `max(depth降, -累积position, -seq)` → **deepest_primary_leaf_backtrack**（最深主链，tie-break 偏好 position-0 主产物+最早发现）。
- 回溯保证 `step[k].product_smiles==step[k+1].substrate_smiles`；`main_chain_length=len(main_steps)`；`pruned_branch_nodes`=不在主链上的已提交节点（标 `is_part_of_scored_main_route:False`）。**步数纯由 ledger 回溯，绝不来自参考答案。**

**超时/重试**（`adapters/llm_client.py:428,493-499`；`nodes.py:516,589-594,645-660`）：每调用 `urlopen(timeout=timeout_s)`（运行时 env=600s，非源码常量；默认 60s）；TimeoutError→`ok=False,error_kind=timeout`，**客户端层不对超时重试**（仅 429 退避）；节点级 `max_attempts=1+max_parse_retries`（默认 2→最多 3 次），每次落 `prediction_call.aN/response.aN`。transport_failed→路径 awaiting_prediction(`prediction_failed:timeout:`)→主导全局。`report.py:59-88` 的 `n_transport_failures` 按**尝试**计 `status==transport_failed` 的响应数。

## 2. 按模型分列简表（全 12 题，三层标注）

> 基线列（整树stop/展开/frontier余/leaf_reason/步/调用/route命中/超时/intake）取自 `call_check.tsv`；导出rule 取自 `extraction_meta`。
> **注：055「解析终点」列因宽度截断显示为 `2-hydroxypentadienoate`，实际 DeepSeek=`2-hydroxypentadienoate II`（II 并入）、Qwen=`2-hydroxypentadienoate`（II 剥离）——见案例三。**
> route命中=该题预测调用中 `conditions.route_scope.chosen_route_name` 与题面路线名完全一致的数量。

### deepseek-v4.1-flash

| 题 | 路线范围(题面) | 氧(题面) | 解析终点 | 整树stop | 展开/24 | frontier余 | 分支leaf_reason | 导出rule | 步 | 调用 | route命中 | 超时 | intake finish/content |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 034 | 3-phenylpropanoate and 3-(3-hy… | null | 2-hydroxypentadienoate | awaiting_prediction | 13 | 0 | target_endpoint_reached | target_shortest | 7 | 12 | 0/12 | 0 | length/0 |
| 055 | catechol degradation to 2-hydr… | null | 2-hydroxypentadienoate **II** | awaiting_prediction | 3 | 0 | model_abstain | deepest_leaf | 2 | 2 | 0/2 | 0 | length/0 |
| 106 | β myrcene degradation | null | — | budget_exhausted | 24 | 15 | (空/frontier) | deepest_leaf | 8 | 22 | 0/22 | 0 | length/0 |
| 012 | Nitroglycerin degradation path… | aerobic | — | awaiting_prediction | 24 | 14 | (空/frontier) | deepest_leaf | 8 | 20 | 0/20 | 0 | length/5488 |
| 016 | p-Cymene degradation to p-cuma… | aerobic | p-cumate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 0 | 0/0 | 0 | length/809 |
| 020 | Toluene degradation to benzoat… | aerobic | benzoate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 1 | 0/1 | 0 | stop/9827 |
| 006 | 1,2-Dichloroethane degradation | aerobic | — | completed | 7 | 0 | all_products_rejected | deepest_leaf | 6 | 1 | 0/1 | 0 | stop/797 |
| 007 | 1,3-Dichloro-2-propanol pathwa… | aerobic | — | awaiting_prediction | 24 | 9 | (空/frontier) | deepest_leaf | 9 | 15 | 0/15 | 0 | length/0 |
| 013 | 4-nitrophenol degradation II | mixed | — | completed | 6 | 0 | all_products_rejected | deepest_leaf | 5 | 2 | 0/2 | 0 | length/0 |
| 017 | Quinaldine  pathway | aerobic | — | completed | 14 | 0 | depth_limit | deepest_leaf | 10 | 8 | 0/8 | 0 | length/0 |
| 005 | 4-Carboxy-4'-Sulfoazobenzene p… | aerobic | — | awaiting_prediction | 24 | 11 | (空/frontier) | deepest_leaf | 9 | 19 | 0/19 | 0 | length/6967 |
| 044 | methylphosphonate degradation I | null | — | awaiting_prediction | 2 | 0 | model_abstain | deepest_leaf | 1 | 2 | 0/2 | 0 | length/0 |

### qwen3.8-max

| 题 | 路线范围(题面) | 氧(题面) | 解析终点 | 整树stop | 展开/24 | frontier余 | 分支leaf_reason | 导出rule | 步 | 调用 | route命中 | 超时 | intake finish/content |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 034 | 3-phenylpropanoate and 3-(3-hy… | null | 2-hydroxypentadienoate | awaiting_prediction | 16 | 0 | target_endpoint_reached | target_shortest | 8 | 22 | 22/22 | 8 | stop/883 |
| 055 | catechol degradation to 2-hydr… | null | 2-hydroxypentadienoate | awaiting_prediction | 3 | 0 | model_abstain | deepest_leaf | 2 | 2 | 2/2 | 0 | stop/800 |
| 106 | β myrcene degradation | null | — | budget_exhausted | 24 | 19 | (空/frontier) | deepest_leaf | 7 | 28 | 28/28 | 6 | stop/750 |
| 012 | Nitroglycerin degradation path… | aerobic | — | budget_exhausted | 24 | 13 | (空/frontier) | deepest_leaf | 8 | 19 | 0/19 | 1 | stop/8095 |
| 016 | p-Cymene degradation to p-cuma… | aerobic | p-cumate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 0 | 0/0 | 0 | stop/774 |
| 020 | Toluene degradation to benzoat… | aerobic | benzoate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 1 | 1/1 | 0 | stop/769 |
| 006 | 1,2-Dichloroethane degradation | aerobic | — | completed | 7 | 0 | all_products_rejected | deepest_leaf | 6 | 1 | 1/1 | 0 | stop/808 |
| 007 | 1,3-Dichloro-2-propanol pathwa… | aerobic | — | budget_exhausted | 24 | 14 | (空/frontier) | deepest_leaf | 9 | 17 | 17/17 | 0 | stop/813 |
| 013 | 4-nitrophenol degradation II | mixed | — | completed | 6 | 0 | all_products_rejected | deepest_leaf | 5 | 2 | 0/2 | 0 | stop/820 |
| 017 | Quinaldine  pathway | aerobic | — | completed | 13 | 0 | depth_limit | deepest_leaf | 10 | 8 | 8/8 | 0 | stop/773 |
| 005 | 4-Carboxy-4'-Sulfoazobenzene p… | aerobic | — | awaiting_prediction | 24 | 20 | (空/frontier) | deepest_leaf | 6 | 32 | 32/32 | 10 | stop/828 |
| 044 | methylphosphonate degradation I | null | — | awaiting_prediction | 2 | 0 | model_abstain | deepest_leaf | 1 | 2 | 2/2 | 0 | stop/780 |

## 3. 停止原因分类（按模型×题号，区分六种真实停因）

| 停因类别 | DeepSeek | Qwen | 判据 |
|---|---|---|---|
| **达到题面指定终点**（叶 target_endpoint_reached） | 016(p-cumate)、020(benzoate)、034(2-hydroxypentadienoate) | 016、020、034 | 导出 rule=target_shortest，叶 reason 带终点 SMILES |
| **工具拒绝所有产物**（all_products_rejected） | 006、013 | 006、013 | 验证 n_accepted==0；006/013 均 in_path_cycle（产物回到本路径祖先分子） |
| **主动放弃**（model_abstain，化学死胡同） | 055、044 | 055、044 | 叶 reason=model_abstain；状态 awaiting 但非故障 |
| **深度到顶**（depth_limit，非答对） | 017(10>=10) | 017(10>=10) | 无终点，最深主叶 depth=max_depth |
| **总展开预算耗尽**（budget_exhausted，24/24 且 frontier>0） | 106 | 106、012、007 | used_expansions=24，frontier 余 15/19/13/14 |
| **预算耗尽前等待/未决**（awaiting_prediction，展开<24 但有 awaiting 兄弟） | 034、055、012、007、005、044 | 034、055、005、044 | any_awaiting 主导（含 model_abstain / prediction_failed） |

> 注：012/007/005 的整树标签 DeepSeek 多为 awaiting_prediction、Qwen 多为 budget_exhausted——同一题两模型搜索进度不同（Qwen 展开更多/更慢），但**叶都是空/frontier**（无终点题，最深主叶未终止）。016/020/006/013/017 两模型整树标签一致。
> **completed 不等于答对**：017=depth_limit、006/013=all_products_rejected 都是 completed。**awaiting 不等于故障**：044/055 是 model_abstain 化学放弃、034 是主链已达终点但兄弟未决。

## 4. 三个真实案例（深度因果）

### 案例一｜106 β-myrcene：无终点 → 预算耗尽 → 最深主叶回溯（不添加终点）

- **题面**：香叶醇 Geraniol，路线范围「β myrcene degradation」，氧条件 null，**未给终点、未给两步上限**。
- **整树**：两模型均 `budget_exhausted`，`used_expansions=24/24`，frontier 余 **DS 15 / Qwen 19**（预算耗尽时仍有大量待展开节点）。无 awaiting 兄弟，故走 policy 第三分支（展开满+frontier>0）。
- **分支层级变化**（path_instances depth 直方图）：
  - DS：d0:1, d1:1, d2:1, **d3:5**, d4:8, d5:8, d6:17, **d7:23**(最宽), d8:4。max_depth=8。
  - Qwen：d0:1, d1:1, d2:1, **d3:5**, d4:10, d5:12, d6:22, **d7:43**。max_depth=7。
  - 前两层（d0/d1）单主链，**第 3 层起分支爆发**（共产物/替代分支），越深越宽。
- **是否曾生成可终止分支**：DS 有 **1 个** `all_products_rejected:in_path_cycle`（d5，产物回到本路径祖先分子，`gates.py:161-162`）——是可终止分支但因环化被拒；Qwen **0 个**终态分支（reason 仅 committed_event/空）。**两模型都没有到达终点的分支**（题面本就没给终点）。
- **7/8 步如何选出**：无 target_hits → `deepest_primary_leaf_backtrack`。Qwen 选中主叶 `S71111111`（depth7，status=**frontier**，reason 空），ancestry 主链：
  `香叶醇 CC(C)=CCCC(C)=CCO → geranial …CC=O → geranic acid …CC(=O)O → 环氧化 …C1(C)OC1C(=O)O → 二醇 …C(C)(O)C(O)C(=O)O → 酮 …C(C)(O)C(=O)C(=O)O → 醛 …C(C)(O)C=O → 酸 …C(C)(O)C(=O)O`（末叶 frontier，未终止）。DS 最深主叶 depth8→8 步。
- **何处耗尽 24 次展开**：24 次展开铺满树（DS 23/Qwen 24 个 expanded 节点），深度推到 8/7，预算在 frontier 仍余 15/19 时耗尽。**步数是导出回溯结果，不是据答案截短**（`pathway_agent_client.py:172-393` 零金标）。
- **超时**：Qwen 106 有 **6 次** transport_failed（超时尝试，节点级重试后 28 响应均成功）；DS 0 次。

### 案例二｜034：叶达终点 ≠ 全局完赛（分支 vs 全局）

- **题面**：路线「3-phenylpropanoate and 3-(3-hydroxyphenyl)propanoate degradation to 2-hydroxypentadienoate」，氧 null，终点=2-hydroxypentadienoate。
- **单条分支（选中叶）**：两模型导出 rule=`target_endpoint_shortest_primary_chain`，叶 reason=`target_endpoint_reached:C=CC=C(O)C(=O)O`（2-hydroxypentadienoate 的规范 SMILES），叶 status=deferred。**主链确实到达指定终点**：DS 7 步、Qwen 8 步（到终点最短主链，两模型搜索路径不同）。
- **整棵搜索树**：两模型全局均 `awaiting_prediction`，frontier=0。原因（`policy.py:414-433`）：**兄弟分支仍 awaiting**——
  - DS：`S212`(d2,model_abstain)、`S3111`(d3,model_abstain)、`S511212`(d5,prediction_failed:atomtool:target_edit…) → 3 个 awaiting。
  - Qwen：`S212`(d2,prediction_failed:atomtool:noop_edit…)、`S41111`(d4,prediction_failed:**empty_response**) → 2 个 awaiting。
  - `any_awaiting=True` 主导全局；终点门只把剩余 frontier 转 deferred（DS 3/Qwen 7 个 `deferred_after_target_endpoint_reached`），不动已 awaiting 的兄弟。
- **结论**：034 是「**分支成功达终点、全局标签仍等待**」的典型。不能因全局 awaiting 判整链失败，也不能因叶达终点判全局完赛。导出选链（7/8 步到终点）是正确可用的主链；全局 awaiting 反映的是*其他分支*的未决预测（含 Qwen 一次 empty_response 空回复、工具 noop_edit 拒绝）。
- **传递差异**：DS route 命中 0/12（intake length/0），Qwen 22/22（intake stop/883）；Qwen 8 次超时尝试（重试后成功）。

### 案例三｜055：「II」误入分子名 → 即停门被静默禁用

- **题面**：路线「catechol degradation to 2-hydroxypentadienoate **II**」，氧 null。“II” 是路线变体后缀，**不是分子名的一部分**。
- **解析身份**（retrieval/prediction 的 `route_scope`）：
  - **DS**：`route_scope` **只有 `target_endpoint` 一个键** = `"2-hydroxypentadienoate II"`（**II 被并入分子名**），**无 `chosen_route_name` 键**。
  - **Qwen**：`{chosen_route_name:"catechol degradation to 2-hydroxypentadienoate II", target_endpoint:"2-hydroxypentadienoate"}`（**II 正确剥离**，路线名保留 II）。
- **II 为何幸存**（`orchestrator_node.py:59-62,75-84`）：确定性正则 `_ROUTE_TO_ENDPOINT_RE` 的捕获类 `[A-Za-z0-9,\-'\s()]+?` 把终点名*之后*的 trailing「II」一并捕获；`_clean_endpoint_phrase` 只剥标点与 `under/in/with/using/…` 等尾词，**从不剥罗马数字**。对比：罗马数字在路线关键词与「to」*之间*（"degradation II to Y"）会被可选变体组 `(?:[IVX0-9]+\s*)?` 吃掉→终点干净；在终点*之后*（"to Y II"）则保留。
- **解析出的身份是否真的进入即停判断**：**进入了，但导致即停门被禁用**。`resolve_target_endpoint_cns`（`pathway_agent_client.py:106-170`）把 `"2-hydroxypentadienoate II"` 小写归一为 `"2-hydroxypentadienoate ii"`→miss `_COMMON_BIOCHEM_ENDPOINTS`（字典只有无 II 的 `2-hydroxypentadienoate`）→在线 PubChem/ChEBI 解析 miss/抛错被吞→`resolved_cns` 空→`target_endpoint_cns=frozenset()`→`nodes.py:183` 的 `if svc.target_endpoint_cns:` 门为 **False**→**永不触发 target_endpoint_reached，且无警告**。对照 DS 034 同名终点（无 II）能解析成 `C=CC=C(O)C(=O)O` 并即停——证明 055 的 II 使即停失效。
- ** proximate 停因**：两模型 055 都在第 2 步 `model_abstain`（供体 delta 退化：唯一可迁移变化是「羰基碳脱一个氢」，added_atoms/bonds 全空，化学上站不住）→状态 awaiting_prediction→全局 awaiting（展开仅 3/24，frontier=0）。**即使主链继续走到 2-hydroxypentadienoate，DS 也因 II 解析失败而无法即停**——这是潜伏 bug，本题被 model_abstain 提前掩盖。
- **结论**：055 暴露两个入口解析缺陷：① trailing 罗马数字并入终点名→即停门静默禁用；② DS `chosen_route_name` 整键缺失（见 §5）。

## 5. 路线名传递差异：两类不同原因（不可混为一谈）

**量化（call_check 基线，12 题）**：
- DeepSeek：104 次预测调用 route 命中 **0/104**；147 次检索 **0/147**；intake `finish=length` **10/12**、`content=0` **7/12**；**全 12 题**缺路线名；0 超时。
- Qwen：134 次调用 route 命中 **113/134**；149 次检索 **119/149**；intake `finish=length` **0/12**（全部 stop 有内容）；仅 **012、013** 缺路线名；**25 次超时尝试**（034=8、106=6、005=10、012=1）。

**原因 A（DeepSeek，系统性工程 bug，影响全部 104 次）**：
1. DeepSeek intake LLM 返回**空 content**（`finish_reason=length`，推理耗尽 max_tokens）→`utils/llm.py:139-147` 抛 RuntimeError→`orchestrator_node.py:253-267` 捕获、记 `orchestrator_llm_fallback`、降级 pathway_prediction(conf0.6)，`validated_llm_constraints` 保持 **None**。
2. 合并约束只剩**确定性提取器**（`orchestrator_node.py:86-145`）：`chosen_route_name` 仅从 preset 或 `_ROUTE_NAME_LABEL_RE`（认「route:/**路线名称:**」标签，:68-71,104-109）取——**题面用的是「路线范围:」标签，不匹配**→`chosen_route_name` 永远 **None**。`target_endpoint` 由 `_ROUTE_TO_ENDPOINT_RE` 从「X degradation to Y」取 Y（故 DS 仍有终点、但 055 带 II）。`route_scope.oxygen_condition` 同样依赖 LLM 约束，DS 全 None（即便 016/020 题面 aerobic）。
3. 后果：DeepSeek 全部预测请求的 `conditions.route_scope.chosen_route_name=None`、`oxygen_condition=None`——**模型拿不到题面路线/氧约束**（0/104）。

**原因 B（Qwen 012/013，模型输出变异，非兜底 bug）**：intake 成功（stop、content>0），但 Qwen LLM 自身把 `chosen_route_name` 留空（这两题路线名「Nitroglycerin degradation pathway」「4-nitrophenol degradation II」无「to Y」终点形），确定性兜底也因「路线范围:」标签不匹配而无法补回→None。**与 DeepSeek 的 length 兜底不同源**，属模型对特定路线名形的理解/输出差异（README：记录能核定请求内容，不能核定模型内部理解）。

**超时与空回复因果**：
- Qwen 25 次超时尝试集中在长推理题（034/106/005/012）；客户端层不对超时重试（仅 429 退避），靠节点级最多 3 次尝试恢复——034 8 次超时尝试最终 0 失败响应（全部重试成功），106 6 次→28 响应均成功。超时主要增加延迟，不必然致失败。
- 空回复有两处：① DeepSeek intake length 兜底（content=0，7/12 题）→route_scope 空（原因 A）；② Qwen 034 兄弟分支 `prediction_failed:empty_response`（预测 LLM 空回复）→该分支 awaiting→主导 034 全局 awaiting。
- DeepSeek 0 超时（推理快、未触 600s），但 intake 频繁 length（推理耗尽 outer max_tokens）——**快但入口空**；Qwen 慢且间歇超时，但入口成功——**慢但入口全**。

## 6. 最先该改的一个问题

**入口任务头 route_scope 直读解析（intake parsing）。**

- **是什么**：让入口确定性解析**直接读题面任务头**的「路线范围:」「氧条件:」字段（兼容 mixed/未指定，题面明确值原样保留、未指定不补猜），并**剥离终点名 trailing 罗马数字变体后缀**（"to Y II"→终点 Y、路线名保留 II）；校验 LLM 输出与明示字段冲突、记录字段来源。
- **为什么是它（证据）**：
  1. **影响面最大且确定性**：DeepSeek **0/104** 预测请求缺 `chosen_route_name`、全 12 题缺路线名，根因是 length 兜底 + `_ROUTE_NAME_LABEL_RE` 只认「路线名称:」不认题面「路线范围:」（`orchestrator_node.py:68-71,104-109`）。这是可确定性修复的工程 bug，一次修复覆盖全部 DeepSeek 请求。
  2. **同时消除 055 即停门静默禁用**：trailing「II」并入终点名→`target_endpoint_cns` 空→即停门 False（`pathway_agent_client.py:106-170`+`nodes.py:183`）。剥 II 后终点可解析、即停恢复。
  3. **正是本轮授权范围**：WINDOW_PLAN「本地 A｜仅做入口增强版」明确「仅解析原题任务头…兼容路线范围和氧条件…题面明确值原样保留，原文未指定不补猜」，且「不要改搜索、终点逻辑和预算」。本问题落在入口解析，不触搜索/终点/预算。
- **不在本轮改的（仅诊断、解释清楚）**：全局 stop_reason 被任一 awaiting 兄弟主导（`policy.py:414-433`，致 034 达终点仍标 awaiting）、model_abstain→awaiting_prediction 标签（致 044/055 化学放弃被标「等待」）——这些属搜索/终点逻辑，本轮**不改**，仅在评分/解读时按三层分开，避免把 completed 当答对、把 awaiting 当故障。
- **边界**：不新增 API/模型调用、不改生产、不读评分数据；不带 case_id 特判；不提供答案/步数/已知产物/外部路线知识。纯字段直读版留作以后独立方案，本轮不接入（依 WINDOW_PLAN）。

## 7. 其他诊断发现（解释，不改）

- **016**：两模型 `completed` 且真达 p-cumate（`target_endpoint_reached:CC(C)c1ccc(C(=O)O)cc1`），**0 次预测调用**（3 步全 recorded_reaction，纯检索）。DS 未传 route/oxygen（retr_ox=None）但仍完赛——因终点经检索 recorded 反应即达，氧约束未阻断检索；Qwen 传了 aerobic。说明「氧字段未传」对*纯检索达终点*题不致命，但对需预测调用的题会丢约束。
- **017**：`completed` 实为 `depth_limit:10>=10`（题面「Quinaldine  pathway」无终点），最深主叶到顶→回溯 10 步。**completed 在此=搜索正常结束（frontier=0、无 awaiting），非答对**。DS 6/Qwen 3 个 depth_limit 叶；Qwen 另有 1 个 all_products_rejected(in_path_cycle,d8)。
- **044**：`awaiting_prediction` 实为 `model_abstain`——第 1 步后分子为磷酸 `O=P(O)(O)O`（P 最高氧化态+5，仅 P/O/H，无 C–P/C–O/可水解键），在允许化学空间（氧化/水解/光解、一步掺氧≤2O、不引新重原子）内无合法下一步→主动放弃。**非超时/故障**，是化学死胡同的真实放弃。
- **006/013**：`completed` 但叶 `all_products_rejected:in_path_cycle:产物回到本路径祖先分子`（两模型均如此；工具拒绝所有产物，产物环回本路径祖先）——搜索正常结束但主链末端产物全被拒，非答对。

## 8. 约束遵守

只写 `C/02/S1_FOCUS/`；未重跑任何题、无付费 LLM 调用、无 GPU；未读 TARGET_REFERENCE/EC_SETS/裸答 A/G1_gold 等参考及评后资料；未改主仓/锁定源码/搜索/终点逻辑/预算；DeepSeek 034 用旧第三次救援样例单列、未重跑；238 次请求摘要审计沿用协调端 `call_check.tsv` 基线、未重复全量核验。导出步数确证纯由 ledger 回溯（零金标）。