# 代码、统计文件与版本对应

[结果总览](../README.md) · [复制与派生文件清单](../SOURCES.tsv) · [发布校验值](../SHA256SUMS)

## 研究代码与归档

| 对象 | 固定版本或归档 | 实际范围 |
|---|---|---|
| H120 组织仓源码基线 | [depending · 3ac9a725](https://github.com/Water-Quality-Risk-Control-Engineering/depending/tree/3ac9a7250a9d90d7dca274bc23ea765efac0bedb) | 12 月 23 日组织锁版。S1、S2 运行记录另列 |
| H120 已签收测试版 | [源码树 b96c4cbd](https://github.com/Water-Quality-Risk-Control-Engineering/depending/tree/b96c4cbd2ef1e52fe63e0767097bd79d550c28ad) · [变更](https://github.com/Water-Quality-Risk-Control-Engineering/depending/commit/b96c4cbd2ef1e52fe63e0767097bd79d550c28ad) | 分支 `feat/m5-full-harness-h120`。相对基线仅修订两个测试文件。验收记录为单测 265 通过、1 未选中，契约测试 33 通过 |
| S1 实跑版本 | [分后端及版本清单](../Fig4_Harness/engineering/code/s1_versions.tsv) | 717 份为 e330c367 系列，GPT 的 001 与 004 复用 fc2a417d 派生版。合计 719 份 |
| S2 执行和收件 | [脚本摘要](../Fig4_Harness/engineering/code/s2_scripts.sha256) · [版本说明](../Fig4_Harness/engineering/code/VERSION.md) · [测试记录](../Fig4_Harness/engineering/code/TESTS.md) | 外置脚本按实跑记录存证，测试版提交不代表全部运行文件 |
| Fig.5 同阵容终表 | [组织仓 6455d6c6](https://github.com/Water-Quality-Risk-Control-Engineering/depending/tree/6455d6c622dd4db70068a416c6c1384f50e316d7/docs/Fig5_六基模阵容对齐收官终表包_2026-12-30) | 表 01、02 为补评记录，05–07 为终表，08 为 140 行合并底表，09 为历史 gpt-6-sol 附录 |
| Fig.6 展示卷 | [证据索引](../Fig6_代表案例/Evidence_Index.tsv) · [答卷清单](../Fig4_Harness/engineering/answers/answer_manifest.tsv) | 按后端、题号、运行标识以及材料摘要绑定 |

组织仓链接沿用原访问权限。公开目录包含既有公开表、原件摘要和汇总核对代码。未公开的部署脚本、逐卷评分理由、签认原件、受限数据和私有代码未在本目录另行发布。

### 显示名称与记录标识

| 显示名称 | 批复统一名称 |
|---|---|
| Grok | grok-4.7 |
| Kimi | kimi-k3 |
| DeepSeek | deepseek-v4.1-flash-1017 |
| Qwen / 千问 | qwen3.8-max |
| GPT5.6 / GPT | gpt-5.6-luna |
| GLM | glm-5.3 |

DeepSeek 的历史运行索引记录为 `deepseek-v4.1-flash`，服务端日期后缀缺独立回执。统一列名按批复登记，历史字段原样保留。

## 汇总程序与源表

[final_tables.py](final_tables.py) 为本次发布的汇总与一致性核对代码。Python 3.10 及以上、openpyxl 3.1 系列。默认校验汇总和文件摘要，`--export` 参数用于将五张派生表写入独立的新目录。程序不连接远端，不调用评测服务。它按既有结果计算汇总和差值，不重新生成历史答卷或复核评审判断。

| 产物 | 原始来源与计算关系 |
|---|---|
| [Fig.4 正式列](../Fig4_Harness/main.tsv) | [totals.tsv](../Fig4_Harness/statistics/totals.tsv) 的全题范围，按六后端的分子和分母分别求和，并与 ALL 校对。百分率为 100 × 分子 / 分母 |
| [阶段差值](../Fig4_Harness/statistics/intervals.tsv) | 按同一题位范围核对阶段率之差。上下界来自原始逐题聚类重采样，未从汇总均值重新估计 |
| [Fig.4 下游](../Fig4_Harness/statistics/fig4_s2.tsv) | 各口径分别核对同位置分母和改善数减退步数。fixed 为修复参考，original 为原参考 |
| [Fig.5 总览](../Fig5_人工评分/summary.tsv) · [Panel A](../Fig5_人工评分/panel_a.tsv) · [Panel B](../Fig5_人工评分/panel_b.tsv) · [跨阶段](../Fig5_人工评分/cross_stage.tsv) | 逐行提取 [Fig5_Summary.xlsx](../Fig5_人工评分/Fig5_Summary.xlsx) 前四个工作表第 5–11 行。逐卷合成公式为 s4、panel_b、s6_ref。未用已舍入的分项均值反算终分。空白字段保留为缺值 |
| [Fig.6 两例](../Fig6_代表案例/Rank_Comparison.tsv) | 核对选中卷身份、逐步记录条数、前后名次比较和整链覆盖记录。案例 EC 按原封存口径保留 |

## 文件对应

[Fig.4 原封存](https://github.com/bgruiiii/EnzymeCAGE-Teacher-Deliverables/tree/9b7b59b646cd8bed1b18e13a436fa9dd94c5f65a/H120_Final_Locked) · [Fig.5 对齐终表](https://github.com/bgruiiii/EnzymeCAGE-Teacher-Deliverables/tree/519980e0f7dccc00d70ad17f8b81d46c212ab4a6/2026-12-30_Fig5_Final) · [Fig.6 原封存](https://github.com/bgruiiii/EnzymeCAGE-Teacher-Deliverables/tree/9b7b59b646cd8bed1b18e13a436fa9dd94c5f65a/Fig6_H120_Cases)

SOURCES.tsv 对应三套材料共存的固定快照 `519980e0`。Fig.4 工作簿的两张总表和六张后端分表共 8 处脚注按签收决定更新，数字、样本范围与其他单元格不变。Fig.5 工作簿和 PDF、Fig.6 工作簿及十张 TSV 保留原字节。SHA256SUMS 涵盖本目录下除清单自身以外的发布文件。
