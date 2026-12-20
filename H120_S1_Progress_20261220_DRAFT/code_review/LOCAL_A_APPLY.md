# 补丁应用说明（独立最小补丁，基于锁定 4b8e8a44）

目标源码根：L=/home/a/.cache/EnzymeCAGE/depending/4b8e8a442f39d37fd914f355e4bff1ef6cc3e88f
（或 4b8e8a44 的独立工作副本；勿改生产缓存原件，建议在独立 worktree/副本应用）

## 文件映射
- patched/face_header.py        -> L/src/pathway_v43/intake/face_header.py   (新增)
- patched/orchestrator_node.py  -> L/src/nodes/orchestrator_node.py          (覆盖)
- patched/constraints.py        -> L/src/pathway_v43/intake/constraints.py   (覆盖)
- patched/extractor.py          -> L/src/pathway_v43/intake/extractor.py     (覆盖)

## 应用（在独立副本）
```bash
cd <独立副本根>
patch -p1 < s1_entry.patch
# 或逐文件复制 patched/ 到对应路径
```
## 验证
见 README 复算（离线，零 API）。真机小范围验证由晨羽02 在可执行配置下启动（本窗不启动）。
## 不改
workflow/nodes.py（搜索/停止/预算）、dispatcher.py（路由）、终点提取逻辑均未触。
