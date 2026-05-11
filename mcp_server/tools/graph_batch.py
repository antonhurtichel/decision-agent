import pyagrum as gum
from fastapi import APIRouter, HTTPException

from ..schemas import BuildGraphRequest
from ..session import session

router = APIRouter(prefix="/graph", tags=["graph"])


@router.post(
    "/build",
    operation_id="build_graph",
    summary="Build graph (batch)",
    description="""\
Token-efficient alternative to calling `add_chance_node`, `add_decision_node`,
`add_utility_node`, and `add_arc` individually. Creates all nodes and arcs in a
single call.

**Execution order**
1. All chance nodes are created first.
2. Then decision nodes.
3. Then utility nodes.
4. Finally all arcs (every referenced node must be declared in the same request
   or already exist in the current session).

**Atomicity / rollback**
If any step fails (duplicate name, invalid arc, etc.) every node created *during
this call* is removed and the graph is left in the state it was before the call.
Nodes that already existed before the call are never touched.

**Response — CPT and utility layouts included**
The response contains `cpt_layouts` and `utility_layouts` so you can call
`set_cpt_flat` / `set_utility_table_flat` immediately without an extra `get_cpt`
or `get_utility_table` call.

Each layout entry has:
- `variable_order`: list of variable names, first varies fastest / last varies slowest.
- `variables`: map of variable name → list of state labels (in order).
- `total_values`: total number of floats expected by the flat setter.
- `flat_index_order`: exact index-to-assignment order for flat values.

**Full request example** (classic umbrella problem):
```json
{
  "chance_nodes": [
    {"name": "Season",  "states": ["Summer", "Winter"]},
    {"name": "Weather", "states": ["Sunny",  "Rainy"]}
  ],
  "decision_nodes": [
    {"name": "Umbrella", "states": ["Take", "Leave"]}
  ],
  "utility_nodes": [
    {"name": "Comfort"}
  ],
  "arcs": [
    {"parent": "Season",  "child": "Weather"},
    {"parent": "Weather", "child": "Comfort"},
    {"parent": "Umbrella","child": "Comfort"}
  ]
}
```

All four lists are optional — omit any that are not needed.
""",
)
def build_graph(req: BuildGraphRequest):
    added_nodes: list[str] = []

    def _rollback():
        for name in reversed(added_nodes):
            try:
                node_id = session.node_ids.pop(name, None)
                if node_id is not None:
                    session.net.erase(node_id)
            except Exception:
                pass

    try:
        # ── 1. Chance nodes ───────────────────────────────────────────────────
        for item in req.chance_nodes:
            if item.name in session.node_ids:
                raise ValueError(f"Node '{item.name}' already exists.")
            var = gum.LabelizedVariable(item.name, item.description, 0)
            for state in item.states:
                var.addLabel(state)
            node_id = session.net.addChanceNode(var)
            session.node_ids[item.name] = node_id
            added_nodes.append(item.name)

        # ── 2. Decision nodes ─────────────────────────────────────────────────
        for item in req.decision_nodes:
            if item.name in session.node_ids:
                raise ValueError(f"Node '{item.name}' already exists.")
            var = gum.LabelizedVariable(item.name, item.description, 0)
            for state in item.states:
                var.addLabel(state)
            node_id = session.net.addDecisionNode(var)
            session.node_ids[item.name] = node_id
            added_nodes.append(item.name)

        # ── 3. Utility nodes ──────────────────────────────────────────────────
        for item in req.utility_nodes:
            if item.name in session.node_ids:
                raise ValueError(f"Node '{item.name}' already exists.")
            var = gum.LabelizedVariable(item.name, item.description, 1)
            node_id = session.net.addUtilityNode(var)
            session.node_ids[item.name] = node_id
            added_nodes.append(item.name)

        # ── 4. Arcs ───────────────────────────────────────────────────────────
        for arc in req.arcs:
            if arc.parent not in session.node_ids:
                raise ValueError(
                    f"Arc parent '{arc.parent}' not found. "
                    f"Declare it in this request or ensure it already exists."
                )
            if arc.child not in session.node_ids:
                raise ValueError(
                    f"Arc child '{arc.child}' not found. "
                    f"Declare it in this request or ensure it already exists."
                )
            try:
                session.net.addArc(session.node_ids[arc.parent], session.node_ids[arc.child])
            except gum.InvalidArc as e:
                raise ValueError(f"Invalid arc {arc.parent} → {arc.child}: {e}") from e
            except gum.DuplicateElement as e:
                raise ValueError(f"Arc {arc.parent} → {arc.child} already exists: {e}") from e

    except (ValueError, Exception) as e:
        _rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Build failed (all changes rolled back): {e}",
        ) from e

    return {
        "status": "Graph built successfully",
        "added_nodes": added_nodes,
        "added_arcs": [f"{a.parent} → {a.child}" for a in req.arcs],
        "cpt_layouts": _cpt_layouts(added_nodes),
        "utility_layouts": _utility_layouts(added_nodes),
    }


def _tensor_layout(tensor) -> dict:
    variable_order = [tensor.variable(i).name() for i in range(tensor.nbrDim())]
    variables = {
        tensor.variable(i).name(): [tensor.variable(i).label(j) for j in range(tensor.variable(i).domainSize())]
        for i in range(tensor.nbrDim())
    }
    total_values = 1
    for labels in variables.values():
        total_values *= len(labels)
    return {
        "variable_order": variable_order,
        "variables": variables,
        "total_values": total_values,
        "flat_order": "variable_order[0] varies fastest; variable_order[-1] varies slowest",
        "flat_index_order": _flat_index_order(tensor, total_values),
    }


def _flat_index_order(tensor, total_values: int) -> list[dict]:
    variables = [tensor.variable(i) for i in range(tensor.nbrDim())]
    result = []

    for index in range(total_values):
        remainder = index
        assignment = {}

        for var in variables:
            state_index = remainder % var.domainSize()
            remainder //= var.domainSize()
            assignment[var.name()] = var.label(state_index)

        result.append({"index": index, "assignment": assignment})

    return result


def _cpt_layouts(node_names: list[str]) -> dict:
    result = {}
    for name in node_names:
        node_id = session.node_ids.get(name)
        if node_id is not None and session.net.isChanceNode(node_id):
            result[name] = _tensor_layout(session.net.cpt(node_id))
    return result


def _utility_layouts(node_names: list[str]) -> dict:
    result = {}
    for name in node_names:
        node_id = session.node_ids.get(name)
        if node_id is not None and session.net.isUtilityNode(node_id):
            result[name] = _tensor_layout(session.net.utility(node_id))
    return result
