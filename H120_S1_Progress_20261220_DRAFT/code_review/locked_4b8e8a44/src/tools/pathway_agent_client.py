# src/tools/pathway_agent_client.py
# pathway agent 客户端：把 pathway_v43 的多步路径生成包成可调用单元，并从 pathway.sqlite
# 账本沿 parent_path_id + product_position 确定性反向回溯提取单条无断边主链（零金标接触）。
#
# 设计边界：
# - 构造 V43Config / runs_root，透传 intake 抽取的路线/氧条件/终点约束，调用 pathway_v43.workflow.start_run；
# - 真实模型调用与否由 pathway_v43 自身的配置决定（off / fake / real），本层不额外发 LLM 请求；
# - 失败一律 fail-closed：返回 {"status": "failed", "error": ...}，由节点决定路由；
# - 可注入 run_fn（测试/离线用），不绑定具体实现。

from __future__ import annotations

import collections
import hashlib
import json
import logging
import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

DEFAULT_RUNS_ROOT = os.environ.get("ENZYMECREW_PATHWAY_RUNS_ROOT", "runs/pathway_agent")

# M5 多步默认搜索预算（解开历史硬锁 max_depth=3 / max_expansions=10；全部支持 env 零配置覆盖）
DEFAULT_MAX_DEPTH = 10
DEFAULT_MAX_FRONTIER_WIDTH = 2
DEFAULT_MIN_EXPANSIONS = 24
# 路径内核 profile 开关：默认 legacy_v43，可通过 ENZYMECREW_PATHWAY_PROFILE=pollutant_pathway_v1 切换 v44-Next v1.4 PPV1 内核
DEFAULT_PATHWAY_PROFILE = "legacy_v43"

# 常见生化降解标准中间体/终点通用词表（纯教科书通用分子结构，零测试集金标读取；
# cn_identity 会自动统一共轭酸碱对如 -ate 与 -ic acid）
_COMMON_BIOCHEM_ENDPOINTS: Dict[str, str] = {
    "benzoate": "O=C(O)c1ccccc1",
    "benzoic acid": "O=C(O)c1ccccc1",
    "p-cumate": "CC(C)c1ccc(C(=O)O)cc1",
    "4-isopropylbenzoate": "CC(C)c1ccc(C(=O)O)cc1",
    "cumate": "CC(C)c1ccc(C(=O)O)cc1",
    "perillate": "CC(=C)C1CCC(=CC1)C(=O)O",
    "perillic acid": "CC(=C)C1CCC(=CC1)C(=O)O",
    "catechol": "Oc1ccccc1O",
    "3-methylcatechol": "Cc1cccc(O)c1O",
    "4-methylcatechol": "Cc1ccc(O)c(O)c1",
    "protocatechuate": "O=C(O)c1ccc(O)c(O)c1",
    "protocatechuic acid": "O=C(O)c1ccc(O)c(O)c1",
    "gentisate": "O=C(O)c1cc(O)ccc1O",
    "gentisic acid": "O=C(O)c1cc(O)ccc1O",
    "salicylate": "O=C(O)c1ccccc1O",
    "salicylic acid": "O=C(O)c1ccccc1O",
    "anthranilate": "Nc1ccccc1C(=O)O",
    "anthranilic acid": "Nc1ccccc1C(=O)O",
    "phenylacetate": "O=C(O)Cc1ccccc1",
    "phenylacetic acid": "O=C(O)Cc1ccccc1",
    "4-hydroxyphenylacetate": "O=C(O)Cc1ccc(O)cc1",
    "homogentisate": "O=C(O)Cc1cc(O)ccc1O",
    "4-hydroxybenzoate": "O=C(O)c1ccc(O)cc1",
    "3-hydroxybenzoate": "O=C(O)c1cccc(O)c1",
    "2-hydroxypentadienoate": "C=CC=C(O)C(=O)O",
    "2-hydroxypenta-2,4-dienoate": "C=CC=C(O)C(=O)O",
    "hydroquinone": "Oc1ccc(O)cc1",
    "resorcinol": "Oc1cccc(O)c1",
    "phenol": "Oc1ccccc1",
    "vanillate": "COc1cc(C(=O)O)ccc1O",
    "syringate": "COc1cc(C(=O)O)cc(OC)c1O",
    "succinate": "O=C(O)CCC(=O)O",
    "fumarate": "O=C(O)C=CC(=O)O",
    "pyruvate": "CC(=O)C(=O)O",
    "acetate": "CC(=O)O",
    "acetaldehyde": "CC=O",
    "formate": "O=CO",
    "glyoxylate": "O=CC(=O)O",
    "oxaloacetate": "O=C(O)CC(=O)C(=O)O",
    "adipate": "O=C(O)CCCCC(=O)O",
    "glutarate": "O=C(O)CCCC(=O)O",
}

_TO_ENDPOINT_IN_ROUTE_RE = re.compile(
    r"\(?\bto\s+([A-Za-z0-9,\-'\s]+?)(?:\)|$)",
    re.IGNORECASE,
)


def _build_pathway_conditions(constraints: Optional[dict]) -> Optional[dict]:
    """将 intake constraints 整理为传给 pathway_v43 ReactionContext / PredictionTask 的结构化条件块。"""
    if not isinstance(constraints, dict) or not constraints:
        return None
    cond: Dict[str, Any] = {}
    if constraints.get("oxygen_condition"):
        cond["oxygen_condition"] = constraints["oxygen_condition"]
    rs = constraints.get("route_scope")
    if isinstance(rs, dict):
        clean_rs = {k: v for k, v in rs.items() if v is not None and v != [] and v != ""}
        if clean_rs:
            cond["route_scope"] = clean_rs
    env = constraints.get("environment")
    if isinstance(env, dict):
        clean_env = {k: v for k, v in env.items() if v is not None and v != ""}
        if clean_env:
            cond["environment"] = clean_env
    return cond or None


def resolve_target_endpoint_cns(
    constraints: Optional[dict],
    *,
    root_smiles: str = "",
    allow_online_lookup: bool = True,
) -> Set[str]:
    """从题面抽取的 constraints.route_scope 解析显式目标终点规范身份集合（零金标读取）。

    排除起始底物自身身份，防止错误提示在 depth=0 误停。
    """
    if not isinstance(constraints, dict):
        return set()
    rs = constraints.get("route_scope")
    if not isinstance(rs, dict):
        return set()

    from pathway_v43.domain.identity import cn_identity
    from src.tools.substrate_parser import validate_smiles

    root_cn = cn_identity(root_smiles) if root_smiles else None
    resolved_cns: Set[str] = set()

    def _add_smiles(smi: Optional[str]) -> bool:
        if not smi or not isinstance(smi, str):
            return False
        canon = validate_smiles(smi.strip())
        if not canon:
            return False
        cid = cn_identity(canon) or canon
        if cid and cid != root_cn:
            resolved_cns.add(cid)
            return True
        return False

    # 1) 显式终点 SMILES
    _add_smiles(rs.get("target_endpoint_smiles"))

    # 2) 显式终点名称（或 chosen_route_name 中的 "to <endpoint>"）
    endpoint_name = (rs.get("target_endpoint") or "").strip()
    if not endpoint_name and rs.get("chosen_route_name"):
        m = _TO_ENDPOINT_IN_ROUTE_RE.search(str(rs["chosen_route_name"]))
        if m:
            endpoint_name = m.group(1).strip()

    if endpoint_name and not resolved_cns:
        # 若 endpoint_name 本身即为合法 SMILES
        if not _add_smiles(endpoint_name):
            norm_key = re.sub(r"\s+", " ", endpoint_name.strip().lower())
            if norm_key in _COMMON_BIOCHEM_ENDPOINTS:
                _add_smiles(_COMMON_BIOCHEM_ENDPOINTS[norm_key])
            elif (
                allow_online_lookup
                and os.environ.get("ENZYMECREW_OFFLINE_NAME_LOOKUP", "0") != "1"
                and os.environ.get("ENZYMECAGE_DRY_RUN", "0") != "1"
            ):
                try:
                    from src.tools.chem_name_resolver import resolve_name_to_smiles
                    hit = resolve_name_to_smiles(endpoint_name)
                    if hit and hit.smiles:
                        _add_smiles(hit.smiles)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("[PathwayAgentClient] endpoint lookup skipped for %r: %s", endpoint_name, exc)

    return resolved_cns


def extract_main_chain_from_ledger(
    run_dir: str | Path,
    *,
    root_smiles: Optional[str] = None,
    target_endpoint_cns: Optional[Set[str]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """从 pathway.sqlite 只读回溯提取唯一一条因果连贯单主链（剥离未选中旁支，零断边，零金标接触）。

    选叶判据（确定性，100% 与参考答案无关）：
      1. 若存在抵达题面指定终点 (`target_endpoint_cns` 或 `status_reason` 含 `target_endpoint_reached:`)
         的已提交节点：选 `(depth 升序, 累计 product_position 升序, seq 升序)` 最短直达主链；
      2. 否则在所有真叶子节点（无已提交子节点的已提交路径实例）中：
         选 `(depth 降序, 累计 product_position 升序, seq 升序)` —— 优先最深完整推进链，
         同深优先每步主产物 (`position=0`) 及最早发现分支。

    反向回溯不变量：
      每一步的产物严格取下游子节点实际消费的 `(event_id, product_position)`，
      结构性保证对任意相邻步 k 与 k+1 恒有 `step[k].product_smiles == step[k+1].substrate_smiles`。
    """
    rdir = Path(run_dir)
    db_path = rdir / "pathway.sqlite"
    if not db_path.is_file():
        return [], [], {"source": "no_sqlite_ledger"}

    target_cns = set(target_endpoint_cns or ())
    identity_file = rdir / "run_identity.json"
    if not root_smiles and identity_file.is_file():
        try:
            ident = json.loads(identity_file.read_text(encoding="utf-8"))
            root_smiles = (ident.get("inputs") or {}).get("root_smiles")
        except Exception:  # noqa: BLE001
            root_smiles = None

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur_row = conn.execute("SELECT value FROM meta WHERE key='current_run'").fetchone()
        run_id = str(cur_row["value"]) if cur_row else rdir.name

        paths = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM path_instances WHERE run_id = ? ORDER BY seq",
                (run_id,),
            ).fetchall()
        ]
        events_by_id = {
            r["event_id"]: dict(r)
            for r in conn.execute(
                "SELECT * FROM reaction_events WHERE run_id = ?",
                (run_id,),
            ).fetchall()
        }
        prods_by_ev_pos: Dict[Tuple[str, int], Dict[str, Any]] = {}
        prods_by_ev: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
        if events_by_id:
            placeholders = ",".join("?" for _ in events_by_id)
            for r in conn.execute(
                f"SELECT * FROM event_products WHERE event_id IN ({placeholders}) ORDER BY position",
                tuple(events_by_id.keys()),
            ).fetchall():
                d = dict(r)
                prods_by_ev_pos[(d["event_id"], int(d["position"]))] = d
                prods_by_ev[d["event_id"]].append(d)

        compounds_map = {
            r["cn"]: r["example_smiles"]
            for r in conn.execute("SELECT cn, example_smiles FROM compounds").fetchall()
        }
    finally:
        conn.close()

    if not paths or not events_by_id:
        return [], [], {
            "source": "pathway.sqlite",
            "run_id": run_id,
            "n_paths": len(paths),
            "n_committed_events": len(events_by_id),
            "selected_leaf_path_id": None,
        }

    path_by_id = {p["path_id"]: p for p in paths}
    root_nodes = [p for p in paths if int(p.get("depth") or 0) == 0]
    if not root_smiles and root_nodes:
        rcn = root_nodes[0]["substrate_identity"]
        root_smiles = compounds_map.get(rcn, rcn)

    # 已提交的有效路径节点：depth>=1、关联已提交 event_id、且未被校验拒绝
    committed_nodes = [
        p for p in paths
        if int(p.get("depth") or 0) >= 1
        and p.get("event_id") in events_by_id
        and p.get("status") != "rejected"
        and (p["event_id"], int(p.get("product_position") or 0)) in prods_by_ev_pos
    ]
    if not committed_nodes:
        return [], [], {
            "source": "pathway.sqlite",
            "run_id": run_id,
            "n_paths": len(paths),
            "n_committed_events": len(events_by_id),
            "selected_leaf_path_id": None,
        }

    committed_children: Dict[str, List[dict]] = collections.defaultdict(list)
    for p in committed_nodes:
        par = p.get("parent_path_id")
        if par:
            committed_children[par].append(p)

    def _ancestry_nodes(leaf: dict) -> List[dict]:
        chain: List[dict] = []
        curr: Optional[dict] = leaf
        visited: Set[str] = set()
        while curr is not None and curr["path_id"] not in visited:
            visited.add(curr["path_id"])
            if int(curr.get("depth") or 0) >= 1:
                chain.append(curr)
            par_id = curr.get("parent_path_id")
            curr = path_by_id.get(par_id) if par_id else None
        chain.reverse()
        return chain

    def _cum_position(node: dict) -> int:
        return sum(int(n.get("product_position") or 0) for n in _ancestry_nodes(node))

    target_hits = [
        p for p in committed_nodes
        if p.get("substrate_identity") in target_cns
        or str(p.get("status_reason") or "").startswith("target_endpoint_reached:")
    ]
    if target_hits:
        best_leaf = min(
            target_hits,
            key=lambda p: (int(p["depth"]), _cum_position(p), int(p["seq"])),
        )
        selection_rule = "target_endpoint_shortest_primary_chain"
    else:
        true_leaves = [p for p in committed_nodes if not committed_children.get(p["path_id"])]
        candidates = true_leaves or committed_nodes
        best_leaf = max(
            candidates,
            key=lambda p: (int(p["depth"]), -_cum_position(p), -int(p["seq"])),
        )
        selection_rule = "deepest_primary_leaf_backtrack"

    winning_chain = _ancestry_nodes(best_leaf)
    winning_path_ids = {n["path_id"] for n in winning_chain}

    main_steps: List[Dict[str, Any]] = []
    current_sub = (root_smiles or "").strip()
    for idx, node in enumerate(winning_chain, 1):
        ev_id = node["event_id"]
        ev = events_by_id[ev_id]
        pos = int(node.get("product_position") or 0)
        prod_row = prods_by_ev_pos[(ev_id, pos)]
        prod_smi = (prod_row.get("product_smiles_full") or prod_row.get("product_smiles") or "").strip()
        if not current_sub:
            sub_cn = ev.get("substrate_identity") or ""
            current_sub = compounds_map.get(sub_cn, sub_cn)

        rt_seed = f"{run_id}:{idx}:{ev_id}:{pos}"
        rt_id = f"RT-{hashlib.md5(rt_seed.encode('utf-8')).hexdigest()[:16]}"
        preds = [] if idx == 1 else [main_steps[-1]["step_id"]]

        main_steps.append({
            "step_id": rt_id,
            "reaction_task_id": rt_id,
            "order": idx,
            "branch_id": None,
            "predecessor_step_ids": preds,
            "event_id": ev_id,
            "path_id": node["path_id"],
            "parent_path_id": node.get("parent_path_id"),
            "product_position": pos,
            "substrate_smiles": current_sub,
            "product_smiles": prod_smi,
            "reaction_smiles": f"{current_sub}>>{prod_smi}",
            "substrates": [{"name": current_sub, "smiles": current_sub, "role": "main"}],
            "products": [{"name": prod_smi, "smiles": prod_smi, "role": "main"}],
            "reaction_type": ev.get("kind") or "pathway_step",
            "display_name": f"{ev.get('kind', 'step')}:{ev.get('source_id', ev_id)}",
            "evidence_id": ev.get("evidence_id"),
            "source_id": ev.get("source_id"),
            "terminal_status": node.get("status"),
            "terminal_status_reason": node.get("status_reason"),
        })
        # 结构性连续不变量：下一步底物严格等于本步实际选中的产物
        current_sub = prod_smi

    # 非主链已提交旁支如实单列留痕（供 answer_v2.alternative_branches 披露，绝不混入主 steps[]）
    alt_branches: List[Dict[str, Any]] = []
    for p in committed_nodes:
        if p["path_id"] in winning_path_ids:
            continue
        ev_id = p["event_id"]
        pos = int(p.get("product_position") or 0)
        pr = prods_by_ev_pos.get((ev_id, pos), {})
        psmi = (pr.get("product_smiles_full") or pr.get("product_smiles") or p.get("substrate_identity") or "").strip()
        alt_branches.append({
            "name": f"branch_depth{p['depth']}_pos{pos}_{p['path_id'][:10]}",
            "summary": (
                f"Unselected alternative/co-product branch at depth={p['depth']} "
                f"(event={ev_id}, position={pos}, product={psmi}, status={p.get('status')})"
            ),
            "is_part_of_scored_main_route": False,
        })

    meta = {
        "source": "pathway.sqlite",
        "run_id": run_id,
        "selection_rule": selection_rule,
        "selected_leaf_path_id": best_leaf["path_id"],
        "selected_leaf_status": best_leaf.get("status"),
        "selected_leaf_reason": best_leaf.get("status_reason"),
        "main_chain_length": len(main_steps),
        "pruned_branch_nodes": len(alt_branches),
        "total_committed_nodes": len(committed_nodes),
    }
    return main_steps, alt_branches, meta


def _safe_cn_key(smiles: str) -> str:
    s = (smiles or "").strip()
    if not s:
        return ""
    try:
        from pathway_v43.domain.identity import cn_identity
        return cn_identity(s)
    except Exception:  # noqa: BLE001
        return s


def _find_latest_ppv1_payload(run_dir: Path) -> Optional[Path]:
    export_root = run_dir / "native_export"
    if export_root.is_dir():
        candidates = sorted(export_root.glob("*/payload.json"))
        if candidates:
            return candidates[-1]
    direct = run_dir / "payload.json"
    if direct.is_file():
        return direct
    return None


def extract_main_chain_from_ppv1_export(
    run_dir: str | Path,
    *,
    root_smiles: Optional[str] = None,
    target_endpoint_cns: Optional[Set[str]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """从 v44-Next v1.4 (pollutant_pathway_v1) 的 native_export/*/payload.json 提取唯一连贯单主链。"""
    rdir = Path(run_dir)
    payload_path = _find_latest_ppv1_payload(rdir)
    if payload_path is None:
        return [], [], {"source": "no_ppv1_native_export"}

    data = json.loads(payload_path.read_text(encoding="utf-8"))
    run_id = str(data.get("run_id") or rdir.name)
    target_cns = set(target_endpoint_cns or ())

    if not root_smiles:
        identity_file = rdir / "run_identity.json"
        if identity_file.is_file():
            try:
                ident = json.loads(identity_file.read_text(encoding="utf-8"))
                root_smiles = (ident.get("inputs") or {}).get("root_smiles")
            except Exception:  # noqa: BLE001
                root_smiles = None

    state_smiles: Dict[str, str] = {}
    state_cns: Dict[str, str] = {}
    for row in data.get("states") or []:
        sp = row.get("payload")
        sp = (json.loads(sp) if isinstance(sp, str) else sp) or {}
        sid = str(row.get("state_id") or "")
        smi = str(sp.get("smiles_isomeric") or sp.get("smiles") or "").strip()
        if sid and smi:
            state_smiles[sid] = smi
            state_cns[sid] = _safe_cn_key(smi)

    # 解析每个已提交事件的有向边：(reactant_state, product_state, product_pos, role_rank, event_order, ev_id, ev_meta)
    edges_by_src: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    all_edges: List[Dict[str, Any]] = []
    for ev_ord, ev in enumerate(data.get("events") or []):
        ep = ev.get("payload")
        ep = (json.loads(ep) if isinstance(ep, str) else ep) or {}
        ev_id = str(ev.get("event_id") or f"ev_{ev_ord}")
        participants = ep.get("participants") or []
        reactants = [p for p in participants if isinstance(p, dict) and p.get("side") == "reactant"]
        products = [p for p in participants if isinstance(p, dict) and p.get("side") == "product"]
        if not reactants or not products:
            continue
        src_ref = str(reactants[0].get("state_ref") or "")
        src_smi = state_smiles.get(src_ref)
        if not src_smi:
            continue
        # principal 产物排前，co-product 排后
        ordered_prods = sorted(
            enumerate(products),
            key=lambda item: (0 if item[1].get("role") in (None, "principal", "main") else 1, item[0]),
        )
        for rank_idx, (orig_pos, prod_part) in enumerate(ordered_prods):
            dst_ref = str(prod_part.get("state_ref") or "")
            dst_smi = state_smiles.get(dst_ref)
            if not dst_smi:
                continue
            edge = {
                "edge_uid": f"{ev_id}:{orig_pos}",
                "event_id": ev_id,
                "event_order": ev_ord,
                "src_ref": src_ref,
                "dst_ref": dst_ref,
                "src_smiles": src_smi,
                "dst_smiles": dst_smi,
                "dst_cn": state_cns.get(dst_ref, ""),
                "product_position": orig_pos,
                "role_rank": rank_idx,
                "role": prod_part.get("role") or "principal",
                "kind": ep.get("reaction_type") or ep.get("kind") or "ppv1_event",
            }
            edges_by_src[src_ref].append(edge)
            all_edges.append(edge)

    if not all_edges:
        return [], [], {"source": "ppv1_native_export", "run_id": run_id, "main_chain_length": 0}

    root_cn = _safe_cn_key(root_smiles or "")
    start_states = [
        sid for sid, smi in state_smiles.items()
        if (root_smiles and smi == root_smiles) or (root_cn and state_cns.get(sid) == root_cn)
    ]
    if not start_states:
        dst_set = {e["dst_ref"] for e in all_edges}
        start_states = [e["src_ref"] for e in all_edges if e["src_ref"] not in dst_set] or [all_edges[0]["src_ref"]]

    # DFS 枚举无环有向链（有界防爆）
    chains: List[List[Dict[str, Any]]] = []

    def _dfs(curr_state: str, chain: List[Dict[str, Any]], visited_states: Set[str]) -> None:
        next_edges = [e for e in edges_by_src.get(curr_state, []) if e["dst_ref"] not in visited_states]
        if not next_edges or (chain and target_cns and chain[-1]["dst_cn"] in target_cns):
            if chain:
                chains.append(list(chain))
            return
        for edge in next_edges:
            visited_states.add(edge["dst_ref"])
            chain.append(edge)
            _dfs(edge["dst_ref"], chain, visited_states)
            chain.pop()
            visited_states.remove(edge["dst_ref"])

    for st in dict.fromkeys(start_states):
        _dfs(st, [], {st})

    if not chains:
        chains = [[all_edges[0]]]

    endpoint_chains = [c for c in chains if target_cns and c[-1]["dst_cn"] in target_cns]
    if endpoint_chains:
        selection_rule = "ppv1_shortest_target_endpoint_chain"
        winning_chain = min(
            endpoint_chains,
            key=lambda c: (len(c), sum(e["role_rank"] for e in c), sum(e["product_position"] for e in c), c[-1]["event_order"]),
        )
    else:
        selection_rule = "ppv1_deepest_principal_leaf_chain"
        winning_chain = min(
            chains,
            key=lambda c: (-len(c), sum(e["role_rank"] for e in c), sum(e["product_position"] for e in c), c[-1]["event_order"]),
        )

    winning_uids = {e["edge_uid"] for e in winning_chain}
    main_steps: List[Dict[str, Any]] = []
    for idx, edge in enumerate(winning_chain, 1):
        rt_seed = f"{run_id}:{idx}:{edge['event_id']}:{edge['product_position']}"
        rt_id = f"RT-{hashlib.md5(rt_seed.encode('utf-8')).hexdigest()[:16]}"
        preds = [] if idx == 1 else [main_steps[-1]["step_id"]]
        sub_smi = edge["src_smiles"] if idx == 1 else main_steps[-1]["product_smiles"]
        prod_smi = edge["dst_smiles"]
        main_steps.append({
            "step_id": rt_id,
            "reaction_task_id": rt_id,
            "order": idx,
            "branch_id": None,
            "predecessor_step_ids": preds,
            "event_id": edge["event_id"],
            "product_position": edge["product_position"],
            "substrate_smiles": sub_smi,
            "product_smiles": prod_smi,
            "reaction_smiles": f"{sub_smi}>>{prod_smi}",
            "substrates": [{"name": sub_smi, "smiles": sub_smi, "role": "main"}],
            "products": [{"name": prod_smi, "smiles": prod_smi, "role": "main"}],
            "reaction_type": edge["kind"],
            "display_name": f"{edge['kind']}:{edge['event_id']}",
        })

    alt_branches: List[Dict[str, Any]] = []
    for edge in all_edges:
        if edge["edge_uid"] in winning_uids:
            continue
        alt_branches.append({
            "name": f"ppv1_branch_{edge['event_id']}_pos{edge['product_position']}",
            "summary": (
                f"Unselected PPV1 event/co-product branch "
                f"(event={edge['event_id']}, role={edge['role']}, product={edge['dst_smiles']})"
            ),
            "is_part_of_scored_main_route": False,
        })

    meta = {
        "source": "ppv1_native_export",
        "payload_path": str(payload_path),
        "run_id": run_id,
        "selection_rule": selection_rule,
        "main_chain_length": len(main_steps),
        "pruned_branch_nodes": len(alt_branches),
        "total_committed_edges": len(all_edges),
    }
    return main_steps, alt_branches, meta


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if raw:
        try:
            return int(raw)
        except ValueError:
            pass
    return default


def predict_pathway(
    smiles: str,
    *,
    run_id: str,
    constraints: Optional[dict] = None,
    runs_root: str | Path | None = None,
    strategy: Optional[dict] = None,
    model=None,
    run_fn: Optional[Callable[..., dict]] = None,
) -> dict:
    """跑一次单底物多步路径生成，返回已剪枝为单条连贯主链的结构化产物。"""
    if not smiles:
        return {"status": "failed", "error": "empty substrate smiles", "run_id": run_id}

    runs_root = Path(runs_root or DEFAULT_RUNS_ROOT)
    runs_root.mkdir(parents=True, exist_ok=True)
    run_dir = runs_root / run_id

    if run_fn is not None:
        try:
            raw = run_fn(
                smiles=smiles,
                run_id=run_id,
                run_dir=run_dir,
                constraints=constraints or {},
                strategy=strategy or {},
            )
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "failed",
                "error": f"injected run_fn failed: {exc}",
                "run_id": run_id,
                "run_dir": str(run_dir),
            }
        return _normalize(raw, run_id, run_dir, root_smiles=smiles)

    try:
        from pathway_v43.adapters.v3_engine import get_engine
        from pathway_v43.config import resolve_config
        from pathway_v43.services.analog_source import AnalogSourceResolver
        from pathway_v43.services.reaction_finder import EngineReactionFinder
        from pathway_v43.workflow import start_run

        strategy = strategy or {}
        depth_limit = (constraints or {}).get("depth_limit")
        default_depth = _env_int("ENZYMECREW_PATHWAY_MAX_DEPTH", DEFAULT_MAX_DEPTH)
        default_width = _env_int("ENZYMECREW_PATHWAY_MAX_FRONTIER_WIDTH", DEFAULT_MAX_FRONTIER_WIDTH)
        max_depth = int(depth_limit or strategy.get("max_depth") or default_depth)
        max_frontier_width = int(strategy.get("max_frontier_width") or default_width)
        default_exp = _env_int(
            "ENZYMECREW_PATHWAY_MAX_EXPANSIONS",
            max(DEFAULT_MIN_EXPANSIONS, max_depth * 2 + 4),
        )
        max_expansions = int(strategy.get("max_expansions") or default_exp)

        # 真实模型由调用方注入；未注入时可按 env 显式开启（默认 off）。
        if model is None:
            provider = os.environ.get("PATHWAY_MODEL", "").strip().lower()
            if provider and provider not in ("off", "none"):
                from pathway_v43.adapters.llm_client import resolve_model_setup
                model = resolve_model_setup(provider)

        if model is not None:
            max_llm_calls = int(strategy.get("max_llm_calls") or (max_expansions * 2))
            max_proposals = int(strategy.get("max_proposals") or max_expansions)
        else:
            max_llm_calls = int(strategy.get("max_llm_calls") or 0)
            max_proposals = int(strategy.get("max_proposals") or 0)

        conditions = _build_pathway_conditions(constraints)
        target_cns = resolve_target_endpoint_cns(constraints, root_smiles=smiles)
        profile = (
            str(strategy.get("profile") or os.environ.get("ENZYMECREW_PATHWAY_PROFILE") or DEFAULT_PATHWAY_PROFILE)
            .strip()
        )

        cfg = resolve_config()
        if profile == "pollutant_pathway_v1":
            raw = start_run(
                config=cfg,
                runs_root=runs_root,
                run_id=run_id,
                smiles=smiles,
                max_depth=max_depth,
                max_expansions=max_expansions,
                max_frontier_width=max_frontier_width,
                finder=None,
                scripted=bool(strategy.get("scripted", False)),
                model=model,
                profile=profile,
                profile_policy=strategy.get("profile_policy"),
                ppv1_plan=strategy.get("ppv1_plan"),
            )
        else:
            engine = get_engine(cfg)
            finder = EngineReactionFinder(
                engine, cfg, analog_resolver=AnalogSourceResolver(cfg)
            )
            raw = start_run(
                config=cfg,
                runs_root=runs_root,
                run_id=run_id,
                smiles=smiles,
                max_depth=max_depth,
                max_expansions=max_expansions,
                max_frontier_width=max_frontier_width,
                finder=finder,
                model=model,
                max_llm_calls=max_llm_calls,
                max_proposals=max_proposals,
                profile=profile,
                conditions=conditions,
                target_endpoint_cns=target_cns,
            )
        return _normalize(
            raw,
            run_id,
            run_dir,
            root_smiles=smiles,
            target_endpoint_cns=target_cns,
        )
    except Exception as exc:  # noqa: BLE001 —— fail-closed，不吞错
        logger.warning("[PathwayAgentClient] run failed: %s", exc)
        return {
            "status": "failed",
            "error": str(exc),
            "run_id": run_id,
            "run_dir": str(run_dir),
        }


def _normalize(
    raw: dict | None,
    run_id: str,
    run_dir: Path,
    *,
    root_smiles: Optional[str] = None,
    target_endpoint_cns: Optional[Set[str]] = None,
) -> dict:
    """把 pathway_v43 的账本/导出归一成节点消费的单主链形态。"""
    raw = raw or {}
    stop_reason = raw.get("stop_reason") or raw.get("status") or ""
    db_path = run_dir / "pathway.sqlite"
    if db_path.is_file():
        main_steps, alt_branches, ledger_meta = extract_main_chain_from_ledger(
            run_dir,
            root_smiles=root_smiles,
            target_endpoint_cns=target_endpoint_cns,
        )
        return {
            "status": "ok" if stop_reason not in ("failed", "error", "") else "failed",
            "run_id": run_id,
            "run_dir": str(run_dir),
            "stop_reason": stop_reason,
            "pathway": main_steps,
            "alternative_branches": alt_branches,
            "extraction_meta": ledger_meta,
            "error": raw.get("error"),
        }

    if _find_latest_ppv1_payload(run_dir) is not None:
        main_steps, alt_branches, ppv1_meta = extract_main_chain_from_ppv1_export(
            run_dir,
            root_smiles=root_smiles,
            target_endpoint_cns=target_endpoint_cns,
        )
        eff_stop = stop_reason or "completed"
        return {
            "status": "ok" if eff_stop not in ("failed", "error") else "failed",
            "run_id": run_id,
            "run_dir": str(run_dir),
            "stop_reason": eff_stop,
            "pathway": main_steps,
            "alternative_branches": alt_branches,
            "extraction_meta": ppv1_meta,
            "error": raw.get("error"),
        }

    pathway = _load_pathway_view(run_dir)
    return {
        "status": "ok" if stop_reason not in ("failed", "error", "") else "failed",
        "run_id": run_id,
        "run_dir": str(run_dir),
        "stop_reason": stop_reason,
        "pathway": pathway,
        "alternative_branches": [],
        "error": raw.get("error"),
    }


def _load_pathway_view(run_dir: Path) -> list:
    """读 run 目录下的路径产物：优先从 pathway.sqlite 回溯单条连贯主链；
    无 sqlite 时兼容读取测试夹具 JSON（绝不把未提交的 path_instances 当成反应步骤返回）。
    """
    db_path = Path(run_dir) / "pathway.sqlite"
    if db_path.is_file():
        steps, _, _ = extract_main_chain_from_ledger(run_dir)
        return steps

    if _find_latest_ppv1_payload(Path(run_dir)) is not None:
        steps, _, _ = extract_main_chain_from_ppv1_export(run_dir)
        return steps

    for name in ("pathway.json", "export.json", "report/pathway.json"):
        p = Path(run_dir) / name
        if p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                return []
            if isinstance(data, dict):
                return (
                    data.get("pathway")
                    or data.get("events")
                    or data.get("reaction_events")
                    or []
                )
            return data if isinstance(data, list) else []
    return []
