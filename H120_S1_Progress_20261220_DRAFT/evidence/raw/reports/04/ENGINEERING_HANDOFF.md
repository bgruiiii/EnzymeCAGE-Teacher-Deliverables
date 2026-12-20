# 04 通用工程回交｜S1_FOCUS_20261219

任务卡：WINDOW_PLAN.md §晨羽04。本卡替代依赖当前 S1 输出的工作。

## 首页结论
- 合成验证 **23/23 通过**（去重/状态传递/污染物名/路线/证据链/重排记录）
- 已有 **12 份 DeepSeek answer_v2** 全部保全（schema 校验 12/12）
- 反应库 5000 rxn / 3155 mol graph 保全
- GPU 空闲，无付费调用，无 S1 依赖计算
- 旧消费者已隔离停止（auto_consume.sh + batch_consumer 进程终止）
- 等待新版 S1 确定后再接

## 保全清单
| 类别 | 数量 | 位置 |
|---|---|---|
| DeepSeek answer_v2 | 12 | 04/run_20261218T071823Z/results/<case>/ |
| 034 救援原版 | 1 | results/answer_v2_034.json |
| 反应库 | 5000 rxn + 4994 center + 3155 graph | assets/reaction_store_v2_extended/ |
| 批量账本 | LEDGER_24.tsv | results/ |
| 旧 SHA256SUMS | 34 files | results/SHA256SUMS |

## 隔离措施
- auto_consume.sh 守护已 kill（0 进程）
- batch_consumer.py 含 skip-if-done（5 处跳过逻辑）
- 无 GPU 进程、无付费 API 调用、无新建池/补资产/重排/重导

## 合成验证覆盖
1. **去重**：model×case×run_id 三维分目录；同键跳过；跨模型隔离
2. **状态传递**：标量/底物/pathway/enrichment/uncertainty 全字段 JSON round-trip
3. **污染物名**：中英文字段序列化保留
4. **证据链**：stage/action/data/timestamp 完整
5. **重排记录**：原序/新序/状态/EC来源/LLM响应内容
6. **路线**：route_id/备选支路/中心代谢入口
7. **已有结果完整性**：12/12 answer_v2 schema 校验

## 红线
未启动 GPU / 未付费 / 未重跑 S1 / 未建池 / 未补资产 / 未重排 / 未重导 / 未读金标 / 未改生产
