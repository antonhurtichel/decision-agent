import math
from typing import Any

from fastapi import APIRouter, HTTPException

from ..schemas import CPTFlatRequest, FlatTablesBatchRequest, UtilityFlatRequest
from ..session import session

router = APIRouter(prefix="/cpt", tags=["cpt"])


@router.post(
    "/batch-flat",
    operation_id="set_tables_flat_batch",
    summary="Set multiple CPT and utility tables (batch-flat)",
    description="""\
Sets many flat CPTs and utility tables in one call. Use this after `build_graph`,
whose response includes `cpt_layouts` and `utility_layouts` with `flat_index_order`.

**Workflow (mandatory)**
1. Build the graph with `build_graph`.
2. For each chance and utility node, read its layout from `cpt_layouts` /
   `utility_layouts`. Prefer `flat_index_order` over mental reconstruction.
3. Call this endpoint once with:
   - `cpts`: `[{"node": "...", "values": [...]}]`
   - `utilities`: `[{"node": "...", "values": [...]}]`
4. Read every returned `interpreted_values` entry before `compute_meu`.

**Flat order rule**
For every table, `variable_order[0]` varies fastest and `variable_order[-1]`
varies slowest. The response repeats the exact interpreted assignment for each
flat index.

**Atomic validation**
All tables are validated before any table is assigned. If one table has the wrong
length, node type, missing node, duplicate table entry, or invalid CPT
probability sums, nothing is written. If only table values are wrong, call this
batch endpoint again with the corrected table values; do not reset the graph
unless nodes or arcs are wrong.
""",
)
def set_tables_flat_batch(req: FlatTablesBatchRequest):
    if not req.cpts and not req.utilities:
        raise HTTPException(
            status_code=400,
            detail="Data Format Error: Provide at least one CPT or utility table to assign.",
        )

    try:
        _ensure_unique_table_nodes("cpts", [item.node for item in req.cpts])
        _ensure_unique_table_nodes("utilities", [item.node for item in req.utilities])

        cpt_plans = [_prepare_cpt_assignment(item) for item in req.cpts]
        utility_plans = [_prepare_utility_assignment(item) for item in req.utilities]

        for plan in cpt_plans + utility_plans:
            plan["tensor"].fillWith(plan["values"])

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Format Error: {str(e)}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to set flat tables batch: {str(e)}") from e

    return {
        "status": "Flat tables assigned successfully",
        "assigned_cpts": [
            _assignment_response(plan["node"], "CPT assigned successfully", plan["tensor"], plan["interpreted_values"])
            for plan in cpt_plans
        ],
        "assigned_utilities": [
            _assignment_response(
                plan["node"],
                "Utility table assigned successfully",
                plan["tensor"],
                plan["interpreted_values"],
            )
            for plan in utility_plans
        ],
        "correction_hint": (
            "Verify every interpreted assignment before compute_meu. If values are under the wrong "
            "states, call set_tables_flat_batch again with reordered values; do not reset_graph unless "
            "nodes or arcs are wrong."
        ),
    }


def _ensure_unique_table_nodes(kind: str, nodes: list[str]) -> None:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for node in nodes:
        if node in seen:
            duplicates.add(node)
        seen.add(node)

    if duplicates:
        formatted = ", ".join(sorted(duplicates))
        raise ValueError(f"Duplicate {kind} entries for node(s): {formatted}. Assign each table at most once.")


@router.post(
    "/chance/flat",
    operation_id="set_cpt_flat",
    summary="Set CPT (flat values)",
    description="""\
Token-efficient alternative to `set_cpt`. Sets the CPT for a CHANCE node by supplying
a flat list of probabilities instead of explicit per-row state assignments.

**Workflow (mandatory)**
1. Call `get_cpt` for the target node to read `variable_order` and `variables`.
2. Build a flat list where **the first variable in `variable_order` varies fastest**
   and **the last variable varies slowest** (pyAgrum tensor order).
3. Call this endpoint with `node` + `values`.
4. Read the returned `interpreted_values`. If any value landed under the wrong
   assignment, call this same endpoint again with corrected `values`; do not reset
   the graph unless the graph structure itself is wrong.

**Order rule illustrated**
`variable_order = ["Weather", "Season"]`
`variables = {"Season": ["Summer", "Winter"], "Weather": ["Sunny", "Rainy"]}`

| index | Weather | Season | value         |
|-------|---------|--------|---------------|
| 0     | Sunny   | Summer | values[0]     |
| 1     | Rainy   | Summer | values[1]     |
| 2     | Sunny   | Winter | values[2]     |
| 3     | Rainy   | Winter | values[3]     |

So `values = [0.9, 0.1, 0.3, 0.7]`.

For a CPT, the chance node itself is usually the fastest axis. That means each
fixed parent context is commonly encoded as consecutive probabilities over the
node states, e.g. `[P(Sunny|Summer), P(Rainy|Summer), ...]` when
`variable_order` starts with `Weather`.

**Constraints**
- `len(values)` must equal the product of all domain sizes (shown in `get_cpt`).
- For each fixed combination of parent states the probabilities over all states of the
  target node must sum to 1.
""",
)
def set_cpt_flat(req: CPTFlatRequest):
    try:
        node_id = session.get_id(req.node)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{req.node}' not found in the current network.") from None

    if not session.net.isChanceNode(node_id):
        raise HTTPException(
            status_code=400, detail=f"Node '{req.node}' is not a CHANCE node. Only chance nodes have CPTs."
        )

    try:
        cpt = session.net.cpt(node_id)

        expected = math.prod(cpt.variable(i).domainSize() for i in range(cpt.nbrDim()))
        if len(req.values) != expected:
            var_info = ", ".join(
                f"{cpt.variable(i).name()}({cpt.variable(i).domainSize()})" for i in range(cpt.nbrDim())
            )
            raise ValueError(
                f"Expected {expected} values for node '{req.node}' [{var_info}], "
                f"but got {len(req.values)}. "
                f"Call `get_cpt` first to check `variable_order` and domain sizes."
            )

        interpreted_values = _interpret_flat_values(cpt, req.values)
        _validate_cpt_groups(req.node, interpreted_values)

        cpt.fillWith(req.values)

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Format Error: {str(e)}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to set CPT for '{req.node}': {str(e)}") from e

    return _assignment_response(req.node, "CPT assigned successfully", cpt, interpreted_values)


@router.post(
    "/utility/flat",
    operation_id="set_utility_table_flat",
    summary="Set utility table (flat values)",
    description="""\
Token-efficient alternative to `set_utility_table`. Sets the utility table for a UTILITY
node by supplying a flat list of values instead of explicit per-row state assignments.

**Workflow (mandatory)**
1. Call `get_utility_table` for the target node to read `variable_order` and `variables`.
2. Build a flat list where **the first variable in `variable_order` varies fastest**
   and **the last variable varies slowest** (pyAgrum tensor order).
3. Call this endpoint with `node` + `values`.
4. Read the returned `interpreted_values`. If any payoff landed under the wrong
   assignment, call this same endpoint again with corrected `values`; do not reset
   the graph unless the graph structure itself is wrong.

**Order rule illustrated**
`variable_order = ["Weather", "UmbrellaDecision"]`
`variables = {"Weather": ["Sunny", "Rainy"], "UmbrellaDecision": ["Take", "Leave"]}`

| index | Weather | UmbrellaDecision | value     |
|-------|---------|------------------|-----------|
| 0     | Sunny   | Take             | values[0] |
| 1     | Rainy   | Take             | values[1] |
| 2     | Sunny   | Leave            | values[2] |
| 3     | Rainy   | Leave            | values[3] |

So `values = [5, 8, 10, -20]`.

Utility tensors may include a singleton utility axis such as `"Utility": ["0"]`.
Keep it in the ordering calculation; because it has one state, it does not add
extra values.

**Constraints**
- `len(values)` must equal the product of all parent domain sizes (shown in `get_utility_table`).
- Utility values can be any real number (positive = reward, negative = cost).
""",
)
def set_utility_table_flat(req: UtilityFlatRequest):
    try:
        node_id = session.get_id(req.node)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{req.node}' not found in the current network.") from None

    if not session.net.isUtilityNode(node_id):
        raise HTTPException(status_code=400, detail=f"Node '{req.node}' is not a UTILITY node.")

    try:
        u = session.net.utility(node_id)

        expected = math.prod(u.variable(i).domainSize() for i in range(u.nbrDim()))
        if len(req.values) != expected:
            var_info = ", ".join(
                f"{u.variable(i).name()}({u.variable(i).domainSize()})" for i in range(u.nbrDim())
            )
            raise ValueError(
                f"Expected {expected} values for utility node '{req.node}' [{var_info}], "
                f"but got {len(req.values)}. "
                f"Call `get_utility_table` first to check `variable_order` and domain sizes."
            )

        interpreted_values = _interpret_flat_values(u, req.values)

        u.fillWith(req.values)

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Format Error: {str(e)}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to set utility table for '{req.node}': {str(e)}") from e

    return _assignment_response(req.node, "Utility table assigned successfully", u, interpreted_values)


def _prepare_cpt_assignment(req: CPTFlatRequest) -> dict[str, Any]:
    try:
        node_id = session.get_id(req.node)
    except KeyError:
        raise ValueError(f"Node '{req.node}' not found in the current network.") from None

    if not session.net.isChanceNode(node_id):
        raise ValueError(f"Node '{req.node}' is not a CHANCE node. Only chance nodes have CPTs.")

    cpt = session.net.cpt(node_id)
    expected = math.prod(cpt.variable(i).domainSize() for i in range(cpt.nbrDim()))
    if len(req.values) != expected:
        var_info = ", ".join(
            f"{cpt.variable(i).name()}({cpt.variable(i).domainSize()})" for i in range(cpt.nbrDim())
        )
        raise ValueError(
            f"Expected {expected} values for node '{req.node}' [{var_info}], "
            f"but got {len(req.values)}. Use the node's flat_index_order to build values."
        )

    interpreted_values = _interpret_flat_values(cpt, req.values)
    _validate_cpt_groups(req.node, interpreted_values)

    return {
        "node": req.node,
        "values": req.values,
        "tensor": cpt,
        "interpreted_values": interpreted_values,
    }


def _prepare_utility_assignment(req: UtilityFlatRequest) -> dict[str, Any]:
    try:
        node_id = session.get_id(req.node)
    except KeyError:
        raise ValueError(f"Node '{req.node}' not found in the current network.") from None

    if not session.net.isUtilityNode(node_id):
        raise ValueError(f"Node '{req.node}' is not a UTILITY node.")

    utility = session.net.utility(node_id)
    expected = math.prod(utility.variable(i).domainSize() for i in range(utility.nbrDim()))
    if len(req.values) != expected:
        var_info = ", ".join(
            f"{utility.variable(i).name()}({utility.variable(i).domainSize()})"
            for i in range(utility.nbrDim())
        )
        raise ValueError(
            f"Expected {expected} values for utility node '{req.node}' [{var_info}], "
            f"but got {len(req.values)}. Use the node's flat_index_order to build values."
        )

    interpreted_values = _interpret_flat_values(utility, req.values)

    return {
        "node": req.node,
        "values": req.values,
        "tensor": utility,
        "interpreted_values": interpreted_values,
    }


def _interpret_flat_values(tensor: Any, values: list[float]) -> list[dict[str, Any]]:
    """Return the exact assignment that pyAgrum's flat fillWith order will use."""
    variables = [tensor.variable(i) for i in range(tensor.nbrDim())]
    interpreted: list[dict[str, Any]] = []

    for index, value in enumerate(values):
        remainder = index
        assignment: dict[str, str] = {}

        for var in variables:
            state_index = remainder % var.domainSize()
            remainder //= var.domainSize()
            assignment[var.name()] = var.label(state_index)

        interpreted.append({"index": index, "assignment": assignment, "value": value})

    return interpreted


def _validate_cpt_groups(node: str, interpreted_values: list[dict[str, Any]]) -> None:
    grouped: dict[tuple[tuple[str, str], ...], float] = {}
    for item in interpreted_values:
        assignment = item["assignment"]
        parent_assignment = tuple((name, state) for name, state in assignment.items() if name != node)
        grouped[parent_assignment] = grouped.get(parent_assignment, 0.0) + float(item["value"])

    bad_groups = [
        (parents, total)
        for parents, total in grouped.items()
        if not math.isclose(total, 1.0, rel_tol=1e-9, abs_tol=1e-9)
    ]
    if bad_groups:
        formatted = "; ".join(
            f"{dict(parents) or '{}'} sums to {total:g}" for parents, total in bad_groups[:5]
        )
        raise ValueError(
            f"Probabilities for each fixed parent assignment must sum to 1. "
            f"Using pyAgrum flat order, invalid groups were: {formatted}."
        )


def _assignment_response(node: str, status: str, tensor: Any, interpreted_values: list[dict[str, Any]]) -> dict[str, Any]:
    variable_order = [tensor.variable(i).name() for i in range(tensor.nbrDim())]
    variables = {
        tensor.variable(i).name(): [tensor.variable(i).label(j) for j in range(tensor.variable(i).domainSize())]
        for i in range(tensor.nbrDim())
    }

    return {
        "node": node,
        "status": status,
        "flat_order": "variable_order[0] varies fastest; variable_order[-1] varies slowest",
        "variable_order": variable_order,
        "variables": variables,
        "interpreted_values": interpreted_values,
        "correction_hint": (
            "Verify every interpreted assignment before compute_meu. If values are under the wrong "
            "states, call this same flat setter again with reordered values; do not reset_graph unless "
            "nodes or arcs are wrong."
        ),
    }
