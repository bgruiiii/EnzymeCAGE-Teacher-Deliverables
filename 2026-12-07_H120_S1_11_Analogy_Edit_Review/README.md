# H120：11 个 S1 类比编辑停步题位的复核包

先看 [逐题说明和希望师兄确认的问题](REVIEW.md)。本包给每个题位提供实际任务输入、原样最终回复、程序判定以及可定位原件的证据。不需要凭转述推测模型说了什么。

**简要发现**：11 个模型×题号位置都发出了真实模型请求并收到 HTTP 200；都在第一步的类比编辑停下。任务中选中的参考变化均只记录了失氢，不包含增删原子、成键或改键。8 个题位模型明确弃权，3 个题位返回 `apply` 但编辑列表为空，原程序拒绝。我们想确认这是原设计的正常终态，还是应有选下一个参考反应或走备用分支的逻辑。

| 题位 | 本轮结果 | 证据 |
| --- | --- | --- |
| Qwen 121 | 明确弃权 | [输入](cases/qwen38max-121/CASE_INPUT.json) · [原始回复](cases/qwen38max-121/MODEL_REPLY.txt) · [程序判定](cases/qwen38max-121/PROGRAM_DECISION.json) · [回执](cases/qwen38max-121/TRACE.json) |
| Qwen 102 | 明确弃权 | [输入](cases/qwen38max-102/CASE_INPUT.json) · [原始回复](cases/qwen38max-102/MODEL_REPLY.txt) · [程序判定](cases/qwen38max-102/PROGRAM_DECISION.json) · [回执](cases/qwen38max-102/TRACE.json) |
| Qwen 122 | 明确弃权 | [输入](cases/qwen38max-122/CASE_INPUT.json) · [原始回复](cases/qwen38max-122/MODEL_REPLY.txt) · [程序判定](cases/qwen38max-122/PROGRAM_DECISION.json) · [回执](cases/qwen38max-122/TRACE.json) |
| Grok 041 | 明确弃权 | [输入](cases/grok47-041/CASE_INPUT.json) · [原始回复](cases/grok47-041/MODEL_REPLY.txt) · [程序判定](cases/grok47-041/PROGRAM_DECISION.json) · [回执](cases/grok47-041/TRACE.json) |
| Grok 082 | 明确弃权 | [输入](cases/grok47-082/CASE_INPUT.json) · [原始回复](cases/grok47-082/MODEL_REPLY.txt) · [程序判定](cases/grok47-082/PROGRAM_DECISION.json) · [回执](cases/grok47-082/TRACE.json) |
| GPT 060 | 明确弃权 | [输入](cases/gpt56_luna-060/CASE_INPUT.json) · [原始回复](cases/gpt56_luna-060/MODEL_REPLY.txt) · [程序判定](cases/gpt56_luna-060/PROGRAM_DECISION.json) · [回执](cases/gpt56_luna-060/TRACE.json) |
| GPT 102 | 明确弃权 | [输入](cases/gpt56_luna-102/CASE_INPUT.json) · [原始回复](cases/gpt56_luna-102/MODEL_REPLY.txt) · [程序判定](cases/gpt56_luna-102/PROGRAM_DECISION.json) · [回执](cases/gpt56_luna-102/TRACE.json) |
| GPT 122 | 明确弃权 | [输入](cases/gpt56_luna-122/CASE_INPUT.json) · [原始回复](cases/gpt56_luna-122/MODEL_REPLY.txt) · [程序判定](cases/gpt56_luna-122/PROGRAM_DECISION.json) · [回执](cases/gpt56_luna-122/TRACE.json) |
| GPT 034 | 申请执行、空编辑被拒 | [输入](cases/gpt56_luna-034/CASE_INPUT.json) · [原始回复](cases/gpt56_luna-034/MODEL_REPLY.txt) · [程序判定](cases/gpt56_luna-034/PROGRAM_DECISION.json) · [回执](cases/gpt56_luna-034/TRACE.json) |
| GPT 103 | 申请执行、空编辑被拒 | [输入](cases/gpt56_luna-103/CASE_INPUT.json) · [原始回复](cases/gpt56_luna-103/MODEL_REPLY.txt) · [程序判定](cases/gpt56_luna-103/PROGRAM_DECISION.json) · [回执](cases/gpt56_luna-103/TRACE.json) |
| GPT 082 | 申请执行、空编辑被拒 | [输入](cases/gpt56_luna-082/CASE_INPUT.json) · [原始回复](cases/gpt56_luna-082/MODEL_REPLY.txt) · [程序判定](cases/gpt56_luna-082/PROGRAM_DECISION.json) · [回执](cases/gpt56_luna-082/TRACE.json) |

## 文件怎么读

- `CASE_INPUT.json`：从真实 `prediction_task.json` 取出的相关结构化输入，含所选参考变化、对齐、编辑规则与题设路线；不是我们事后构造的样例，也不是完整的供应商请求。供体迁移中的 `target_expectation` 是当时的任务输入，不是评测参考答案。
- `MODEL_REPLY.txt`：供应商最终回复文本原样导出，保留原来的 JSON/围栏、换行与内容；从 HTTP 回复的可见正文字段提取，和程序保存的同题同轮终态正文逐字一致。未包含供应商隐藏推理字段。
- `PROGRAM_DECISION.json`：原报告根节点状态、程序解析的决定、编辑列表和原检查的回执，并附实际用掉的展开/调用数及提交事件数。
- `TRACE.json`：轮次、任务、账本请求号、HTTP/结束标记、真实输出上限字段及源文件 SHA256。`INDEX.tsv` 汇总全部题位；`SHA256SUMS` 核本包文件。

范围仅为这 11 个题位、8 道不同原题。未包含密钥、请求头、完整聊天记录、内部绝对路径、裸模对照或参考答案。没有为本包重跑模型，也没有调整原门限。
