# 组织分支、实跑与测试锁版

2026 年 12 月 29 日 09:02 UTC 回读的原组织锁版为 `3ac9a7250a9d90d7dca274bc23ea765efac0bedb`，对应 `Water-Quality-Risk-Control-Engineering/depending` 的 `feat/m5-full-harness-h120` 分支。历史实跑使用下表所列派生版本及外置脚本。

| 记录 | 对应版本 |
|---|---|
| 组织代码基线 | `3ac9a7250a9d90d7dca274bc23ea765efac0bedb`。12 月 23 日锁版曾与首次部署 229 个文件核对 |
| 实跑 S1 | 719 份中 717 份记录为 `e330c367f250def566d65167b5b5d40557643b3e` 系列，其中 114 份直接记录该 SHA，其余带实际入口、传输及恢复版本。该提交相对组织基线改动历史清单和证明绑定，并含测试改动 |
| GPT 已验复用 | GPT 001 与 004 使用官方 TLS 派生版 `fc2a417d34040d353018fe78c2dc6d1071342589`，在 e330c367 上增加本地 CONNECT 传输 |
| 实跑 R0 与 S2 | R0 初始资产冻结记录为 `d500e81c46d622354c17727d09927ccb5a4910b3`。实载 R0 模块 `r0.py` SHA-256 为 `5c7726cd7e724ef550dbc60f127378337ac0756ba795de99a7f59d6db4638700`。产线另有分阶段初排、重排调度、验收与导出脚本 |
| 独立组织分支的测试修订 | 基于原组织锁版。合并测试补丁 SHA-256 为 `f1e3a2ee70166a438902e6850d61e19d38528120649e43bc20419006b1a62821`。两份目标测试文件与已通过 CI 的验收副本逐字节一致 |

## 独立测试修订

首轮两处 mock 兼容差异与历史隔离提交 `94523988bcebfac02f8993e2df0fbbbbea2417fe` 的对应差异一致。新增修订仅调整保守筛查测试夹具的模拟接收状态。两份修订适用同一原组织锁版，差异限于两个测试文件。该修订的提交对应测试验收版本，实跑依据仍为上表所列 S1 派生版本及 S2 脚本摘要。

[组织仓独立测试修订 `b96c4cbd2ef1e52fe63e0767097bd79d550c28ad`](https://github.com/Water-Quality-Risk-Control-Engineering/depending/commit/b96c4cbd2ef1e52fe63e0767097bd79d550c28ad)。父版本为原组织锁版 `3ac9a7250a9d90d7dca274bc23ea765efac0bedb`。

[按模型的实跑 S1 版本计数](s1_versions.tsv) · [实跑 S2 脚本 SHA-256](s2_scripts.sha256) · [CI 验收](TESTS.md)
