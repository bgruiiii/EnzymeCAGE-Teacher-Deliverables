
### deepseek-v4.1-flash

| 题 | 路线范围(题面) | 氧(题面) | 解析终点 | 整树stop | 展开/24 | frontier余 | 分支leaf_reason | 导出rule | 步 | 调用 | route命中 | 超时 | intake finish/content |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 034 | 3-phenylpropanoate and 3-(3-hy | null | 2-hydroxypentadienoate | awaiting_prediction | 13 | 0 | target_endpoint_reached | target_shortest | 7 | 12 | 0/12 | 0 | length/0 |
| 055 | catechol degradation to 2-hydr | null | 2-hydroxypentadienoate | awaiting_prediction | 3 | 0 | model_abstain | deepest_leaf | 2 | 2 | 0/2 | 0 | length/0 |
| 106 | β myrcene degradation | null | — | budget_exhausted | 24 | 15 | (空/frontier) | deepest_leaf | 8 | 22 | 0/22 | 0 | length/0 |
| 012 | Nitroglycerin degradation path | aerobic | — | awaiting_prediction | 24 | 14 | (空/frontier) | deepest_leaf | 8 | 20 | 0/20 | 0 | length/5488 |
| 016 | p-Cymene degradation to p-cuma | aerobic | p-cumate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 0 | 0/0 | 0 | length/809 |
| 020 | Toluene degradation to benzoat | aerobic | benzoate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 1 | 0/1 | 0 | stop/9827 |
| 006 | 1,2-Dichloroethane degradation | aerobic | — | completed | 7 | 0 | all_products_rejected | deepest_leaf | 6 | 1 | 0/1 | 0 | stop/797 |
| 007 | 1,3-Dichloro-2-propanol pathwa | aerobic | — | awaiting_prediction | 24 | 9 | (空/frontier) | deepest_leaf | 9 | 15 | 0/15 | 0 | length/0 |
| 013 | 4-nitrophenol degradation II | mixed | — | completed | 6 | 0 | all_products_rejected | deepest_leaf | 5 | 2 | 0/2 | 0 | length/0 |
| 017 | Quinaldine  pathway | aerobic | — | completed | 14 | 0 | depth_limit | deepest_leaf | 10 | 8 | 0/8 | 0 | length/0 |
| 005 | 4-Carboxy-4'-Sulfoazobenzene p | aerobic | — | awaiting_prediction | 24 | 11 | (空/frontier) | deepest_leaf | 9 | 19 | 0/19 | 0 | length/6967 |
| 044 | methylphosphonate degradation  | null | — | awaiting_prediction | 2 | 0 | model_abstain | deepest_leaf | 1 | 2 | 0/2 | 0 | length/0 |

### qwen3.8-max

| 题 | 路线范围(题面) | 氧(题面) | 解析终点 | 整树stop | 展开/24 | frontier余 | 分支leaf_reason | 导出rule | 步 | 调用 | route命中 | 超时 | intake finish/content |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 034 | 3-phenylpropanoate and 3-(3-hy | null | 2-hydroxypentadienoate | awaiting_prediction | 16 | 0 | target_endpoint_reached | target_shortest | 8 | 22 | 22/22 | 8 | stop/883 |
| 055 | catechol degradation to 2-hydr | null | 2-hydroxypentadienoate | awaiting_prediction | 3 | 0 | model_abstain | deepest_leaf | 2 | 2 | 2/2 | 0 | stop/800 |
| 106 | β myrcene degradation | null | — | budget_exhausted | 24 | 19 | (空/frontier) | deepest_leaf | 7 | 28 | 28/28 | 6 | stop/750 |
| 012 | Nitroglycerin degradation path | aerobic | — | budget_exhausted | 24 | 13 | (空/frontier) | deepest_leaf | 8 | 19 | 0/19 | 1 | stop/8095 |
| 016 | p-Cymene degradation to p-cuma | aerobic | p-cumate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 0 | 0/0 | 0 | stop/774 |
| 020 | Toluene degradation to benzoat | aerobic | benzoate | completed | 3 | 0 | target_endpoint_reached | target_shortest | 3 | 1 | 1/1 | 0 | stop/769 |
| 006 | 1,2-Dichloroethane degradation | aerobic | — | completed | 7 | 0 | all_products_rejected | deepest_leaf | 6 | 1 | 1/1 | 0 | stop/808 |
| 007 | 1,3-Dichloro-2-propanol pathwa | aerobic | — | budget_exhausted | 24 | 14 | (空/frontier) | deepest_leaf | 9 | 17 | 17/17 | 0 | stop/813 |
| 013 | 4-nitrophenol degradation II | mixed | — | completed | 6 | 0 | all_products_rejected | deepest_leaf | 5 | 2 | 0/2 | 0 | stop/820 |
| 017 | Quinaldine  pathway | aerobic | — | completed | 13 | 0 | depth_limit | deepest_leaf | 10 | 8 | 8/8 | 0 | stop/773 |
| 005 | 4-Carboxy-4'-Sulfoazobenzene p | aerobic | — | awaiting_prediction | 24 | 20 | (空/frontier) | deepest_leaf | 6 | 32 | 32/32 | 10 | stop/828 |
| 044 | methylphosphonate degradation  | null | — | awaiting_prediction | 2 | 0 | model_abstain | deepest_leaf | 1 | 2 | 2/2 | 0 | stop/780 |
