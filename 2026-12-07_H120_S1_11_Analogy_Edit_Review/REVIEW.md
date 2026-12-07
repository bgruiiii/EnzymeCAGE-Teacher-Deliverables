# 给师兄：H120 的 11 个 S1 类比编辑停步题位，请确认预期行为

师兄好，我们在做六模型接同一套 Harness 的降解路径对照。补收后有 **11 个模型×题号位置（8 道不同原题）**，不是接口没回话，而是**在第一步类比编辑后没形成可提交的反应**。我们已核真实请求、回包和程序给出的原因。想请你从原设计判断：这里应该就此停下，还是应该换一个参考反应或走已有的备用分支。我们不想为了收齐结果擅自放宽化学检查，也不请你代答题。

## 一、先排除「实验没有调用大模型」

- `.env.example` 的 `PATHWAY_MODEL=off` 说明未显式开启时的默认行为，**不是这次实际执行的设置**。晨宇正式入口在 `code/native_runner/staged.py:470` 显式设 `PATHWAY_MODEL=openai_compatible`。这份旧代码在 `src/tools/pathway_agent_client.py:80` 读取设置并装配模型，在原 `start_run(..., model=model, ...)` 中传入；`pathway_v43/adapters/llm_client.py:60` 定义真实提供者标识为 `openai_compatible`。这里用的是这一版本的真实标识，不需要把字面字符串改成 `real`。
- 六路都有真实请求证据：本页列出 Qwen、Grok、GPT 的逐题回执；另抽查了 DeepSeek `REQ_cba8f4fc149125f7`、GLM `REQ_928d034cf35c4cdf`、Kimi `REQ_30c21867d8974c18`，均有 HTTP 200，请求体和原始回包 SHA 与账本一致。不代表每个确定性检索步骤都要发模型。
- **本页 11 题每题均核到真实 HTTP 200 和正常结束标记**，不是长度截断、空回包或额度问题。实际输出上限为 65536；Qwen 用 `max_tokens`，Grok/GPT 用 `max_output_tokens`。回包落盘并由原程序解析，逐题证据见文末。
- 这 11 个报告的预算是深度 3、展开上限 10、模型调用上限 12、新提案上限 10。每题实耗都是 **展开 1、模型调用 1、新提案 0**，已提交反应都是 **0**。因此不是触发 3 层或 12 次调用上限，而是在根节点停了。

## 二、11 题共有的输入情况

逐一读了真实 `prediction_task.json`：全部走的是 **`analogy_edit`**（给定一个参考反应及其映射，尝试把原变化搬到当前分子），未观察到本轮继续走新的产物提议。11 份任务的 `donor.transform` 都只有 **1 个 `h_loss_maps`** 项；`h_gain_maps`、增删原子、成键、键变化、电荷变化均为空。以下“模型理由”是对原回包的转述，**不是我们已经确认的化学结论**。

## 三、8 个题位：模型明确弃权

以下都是 `decision=abstain`，程序记 `model_abstain`，没有提交反应。

1. **Qwen 121，2,6-Dihydroxybenzoate，γ-resorcylate degradation II。** 模型说参考变化只记录了映射位点 6 的隐式氢损失，现有编辑指令不能只改芳环碳的氢标签而给出一条非空的结构编辑；输入也未授权新增氧。所以不提出这一步。
2. **Qwen 102，2-Propylphenol，2-propylphenol degradation。** 模型认为按映射只失氢会留下欠价芳基；若要表达它理解的羟化，需要明确新增氧并成键，但给定变化没有这些操作，所以弃权。
3. **Qwen 122，2,6-Dihydroxybenzoate，γ-resorcylate degradation I。** 模型指出映射到当前分子的位置已经与氧相连，认为该位点没有可去掉的隐式氢；编辑语言也没有独立失氢操作，不能给出它要的变化。
4. **Grok 041，输入记录为 succinyl-CoA，题面路线名为 propanoyl CoA degradation I。** 模型说参考反应中失氢与未被映射片段的成键有关，而当前分子没有它认为相应的反应中心；参考变化只剩下一个失氢标记，无法用已有编辑操作完成。这里按任务中的实际输入名称记，不把底物和路线名混为一谈。
5. **Grok 082，3-hydroxypropanoyl-CoA(4-)，acrylate degradation I。** 模型说给定参考只留下一个失氢位点，没有其它成键或电荷改变，现有编辑表示不能落实这一步；它同时对参考映射和当前底物反应中心的对应关系提出疑问。参见回包理由中的 `mapped_unverified`。
6. **GPT 060，2-Azaniumyl-3-(3-oxoprop-1-enyl)but-2-enedioate，2-amino-3-carboxymuconate semialdehyde degradation to 2-hydroxypentadienoate。** 模型认为映射到的碳已经是失氢后的标签，所以没有可执行编辑；参考产物多出的氧也没有进入给定的新增原子/键定义，不能凭它补上。
7. **GPT 102，2-Propylphenol，同 Qwen 102 原题。** 模型认为参考只规定失氢，未规定加氧或成键；当前羟基已有成键关系，不能在保持指定映射且不引入未定义结构的前提下完成转换。同一原题上两个模型都弃权，但理由角度不同。
8. **GPT 122，2,6-Dihydroxybenzoate，同 Qwen 122 原题。** 模型认为映射后只有隐式氢变化，不能形成非空编辑；参考产物里未纳入该变化的氧也不能当作新增原子。这个题位与 Qwen 122 都卡在「给定变化不足以表达有效编辑」。

## 四、3 个题位：模型说要应用，但编辑列表是空的

三个都是 `decision=apply`、`edits=[]`。模型在文字里描述了目标变化，但没给程序可执行的编辑；原 atomtool 均拒绝，准确错误为 `prediction_failed:atomtool:noop_edit_not_allowed:empty_edits_rejected`。这不是没收到回复，也不是生成出来的有效反应被桥接漏掉。

9. **GPT 034，3-(3-Hydroxyphenyl)propanoate，3-phenylpropanoate and 3-(3-hydroxyphenyl)propanoate degradation to 2-hydroxypentadienoate。** 文字理由把它解释为映射中心碳由 CH2 变为 CH；由于模型又声称不需要改键或增删原子，实际返回空编辑，门禁拒绝。
10. **GPT 103，2-Isopropylphenol，2-isopropylphenol degradation。** 文字说只更改对应碳的隐式氢标签、不改变显式结构，仍选了 `apply`，但没有给出任何可执行编辑，门禁拒绝。
11. **GPT 082，3-hydroxypropanoyl-CoA(4-)，同 Grok 082 原题。** 文字说只在羰基邻位失氢、键与键级不变，模型还声称无需显式编辑；因此返回空编辑，门禁拒绝。这和 Grok 082 很接近：Grok 选择弃权，GPT 选择应用但没交出编辑，最后两边均没有合法反应。

## 五、想请师兄确认这三件事

1. **这种参考反应应不应该进入类比编辑？** 如果映射后的 `transform` 只含失氢，不含当前协议可执行的结构变化，本来就允许把它选给模型吗？还是应在选参考反应或构建任务时先识别出来？想确认我们看到的是上游表示缺项、参考选择问题，还是有意保留的边界。
2. **弃权或空编辑后，原设计应不应该试下一个参考？** 本批均在第一次调用后停止，虽有参考候选审查记录，但不能据此断定还有其它合法供体。如果有，应该按已冻结的规则换供体、转到已有的其他预测模式，还是这一题在原流程里就到此为止？
3. **如果这是预期行为，评测怎么记最准确？** 我们建议区分「模型弃权」「模型给空编辑被拒」「接口无响应」，不把前两者写成科学上不存在路径。若你确认有应走未走的分支，也请指出原入口/条件，我们先做小样回归，不采纳空编辑、不放宽检查。

另两类工程题（Kimi 账户暂停、GLM 输出截断）由我们单独补收，不需要你判断付费接口或额度。

## 附：逐题回执定位

下表已按同题同轮的终态尝试关联真实供应商回复，原始请求和回包均以实际字节核对账本。参考审查数是任务里的 `alternatives_considered` 记录数，不是已证明可用的其它参考反应数。

| 题位 | 终态任务 | 请求号 | 正常结束标记 / 实际输出上限 | 参考审查记录数 |
| --- | --- | --- | --- | ---: |
| Qwen 121 | `T_207af115d8ae0068a4c7` / a1 | `REQ_c889f62c6b9144c8` | `stop` / `max_tokens=65536` | 19 |
| Qwen 102 | `T_29d66da704da5f9912da` / a1 | `REQ_42c86dbe26fc49b4` | `stop` / `max_tokens=65536` | 14 |
| Qwen 122 | `T_2187b23891f52444dd51` / a1 | `REQ_22353c414f2c4c20` | `stop` / `max_tokens=65536` | 19 |
| Grok 041 | `T_24844685c28a57e348fd` / a1 | `REQ_7e0d3779cacc415d` | `completed` / `max_output_tokens=65536` | 7 |
| Grok 082 | `T_c678d55b3f59c5bb785a` / a1 | `REQ_bf1d7d7ce9f74a31` | `completed` / `max_output_tokens=65536` | 7 |
| GPT 060 | `T_c414565cf8706b1115f9` / a1 | `REQ_ba914a6d906b4b45` | `completed` / `max_output_tokens=65536` | 13 |
| GPT 102 | `T_bb078d5cf48633b0c81b` / a1 | `REQ_78d0d747531a433c` | `completed` / `max_output_tokens=65536` | 14 |
| GPT 122 | `T_4b1abc66dd3aaddd9ab1` / a1 | `REQ_80eaf7259cfc4223` | `completed` / `max_output_tokens=65536` | 19 |
| GPT 034 | `T_1f2808d4bbbd275d64e0` / a1 | `REQ_9262a0f066de4f5b` | `completed` / `max_output_tokens=65536` | 14 |
| GPT 103 | `T_ccfe62d85509baeef2af` / a1 | `REQ_119556e7785343f6` | `completed` / `max_output_tokens=65536` | 18 |
| GPT 082 | `T_e974cc80a5393bcd9fab` / a1 | `REQ_ca87b9c72a5f4aca` | `completed` / `max_output_tokens=65536` | 7 |

轮次：Qwen 121 为 `r5_65536_nopath`；Qwen 102、122 为 `r6_65536_nopath`；Grok 为 `opencode_r12_nopath`；GPT 为 `opencode_r3_nopath`。每题原入口为相应 `queues/<model>/<round>/flows/<case>/stages/S1/` 中的 `report.json`、`runs/<run_id>/results/<task_id>/prediction_task.json`、`prediction_response.a1.json`。本件不含 API 密钥、裸答结果或参考答案。
