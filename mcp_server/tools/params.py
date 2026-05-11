from typing import Annotated

from fastapi import APIRouter, HTTPException, Path

from ..schemas import CPTRequest, NoflatTablesBatchRequest, UtilityTableRequest
from ..session import session

router = APIRouter(prefix="/cpt", tags=["cpt"])


@router.post(
    "/batch-noflat",
    operation_id="set_tables_noflat_batch",
    summary="Set multiple CPT and utility tables (explicit rows)",
    description="""\
Sets many CPTs and utility tables in one call using the explicit-row, non-flat
format. Use this after all nodes and arcs already exist.

**Request**
- `cpts`: list of `{ "node": "...", "entries": [...] }` requests accepted by `set_cpt_noflat`.
- `utilities`: list of `{ "node": "...", "entries": [...] }` requests accepted by `set_utility_table_noflat`.

This endpoint is a convenience batch wrapper around the explicit-row setters. If
one table fails, previously assigned tables in the same call may already be in
the graph; inspect the returned error and correct the failed table.
""",
)
def set_tables_noflat_batch(req: NoflatTablesBatchRequest):
    if not req.cpts and not req.utilities:
        raise HTTPException(
            status_code=400,
            detail="Data Format Error: Provide at least one CPT or utility table to assign.",
        )

    assigned_cpts = []
    assigned_utilities = []

    try:
        _ensure_unique_table_nodes("cpts", [item.node for item in req.cpts])
        _ensure_unique_table_nodes("utilities", [item.node for item in req.utilities])

        for item in req.cpts:
            assigned_cpts.append(set_cpt_noflat(item))
        for item in req.utilities:
            assigned_utilities.append(set_utility_table_noflat(item))
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Format Error: {str(e)}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to set noflat tables batch: {str(e)}") from e

    return {
        "status": "Explicit-row tables assigned successfully",
        "assigned_cpts": assigned_cpts,
        "assigned_utilities": assigned_utilities,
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
    "/chance",
    operation_id="set_cpt_noflat",
    summary="Set CPT (explicit rows)",
    description="""\
This tool sets the Conditional Probability Table (CPT) for a CHANCE node (see `ChanceNodeRequest`: `name` + `states` in the API models).

**What each piece means**
- **Parent pairs** `[parent_node, parent_state]`: one pair per parent of this chance node (arcs must exist parent → this node). `parent_node` is the parent's `name`; `parent_state` must be one of that parent's `states` (chance) or action labels (decision).
- **Your node's pair** `[node, node_state]`: `node` must be the **same string** as the top-level `node` field. `node_state` is one of **this** chance node's `states`. The row specifies: "given the parents' configuration, this is the probability of being in `node_state`."
- **The number** at the end: P(node = node_state | parents). Must be between 0.0 and 1.0. For each fixed combination of parent states, the probabilities over **all** of your node's states should sum to 1.

**Full request example** (graph: `Season` → `Weather`; `Season.states` includes Summer/Winter; `Weather.states` includes Sunny/Rainy):

```json
{
  "node": "Weather",
  "entries": [
    [["Season", "Summer"], ["Weather", "Sunny"], 0.9],
    [["Season", "Summer"], ["Weather", "Rainy"], 0.1],
    [["Season", "Winter"], ["Weather", "Sunny"], 0.3],
    [["Season", "Winter"], ["Weather", "Rainy"], 0.7]
  ]
}
```

First row: parents say Summer; the row assigns 0.9 to Weather=Sunny. Second row: same parents, Rainy gets 0.1 (Sunny+Rainy sum to 1 for Summer). Third/fourth rows do the same for Winter.
""",
)
def set_cpt_noflat(req: CPTRequest):
    try:
        node_id = session.get_id(req.node)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{req.node}' not found in the current network.") from None

    if not session.net.isChanceNode(node_id):
        raise HTTPException(
            status_code=400, detail=f"Node '{req.node}' is not a CHANCE node. Only chance nodes have CPTs."
        )

    try:
        cpt = session.net.cpt(req.node)
        node_labels: dict = {}

        for row in req.entries:
            if not row or not isinstance(row[-1], (int, float)):
                raise ValueError(
                    f"Each entry must end with a numeric probability (0.0 to 1.0). "
                    f"Example: [['Parent', 'State'], ['{req.node}', 'State'], 0.8]. Got: {row[-1] if row else 'empty'}"
                )
            prob = float(row[-1])

            assignment: dict = {}
            for pair in row[:-1]:
                if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
                    raise ValueError(
                        f"Invalid pair format: {pair!r}. Use [node, label]. Example: [['NodeA', 'Label1'], 0.5]"
                    )
                var_name, label = str(pair[0]), str(pair[1])

                if var_name not in node_labels:
                    try:
                        var_id = session.get_id(var_name)
                    except KeyError:
                        raise ValueError(f"Conditioning node '{var_name}' does not exist.") from None

                    if session.net.isUtilityNode(var_id):
                        raise ValueError(
                            f"Node '{var_name}' is a UTILITY node. Utility nodes cannot be used to condition probabilities. "
                            f"Use only Chance or Decision nodes."
                        )
                    if not (session.net.isChanceNode(var_id) or session.net.isDecisionNode(var_id)):
                        raise ValueError(
                            f"Node '{var_name}' must be a CHANCE or DECISION node to condition '{req.node}'."
                        )

                    var = session.net.variable(var_id)
                    node_labels[var_name] = {var.label(i) for i in range(var.domainSize())}

                if label not in node_labels[var_name]:
                    valid = ", ".join(sorted(node_labels[var_name]))
                    raise ValueError(
                        f"Label '{label}' is not valid for '{var_name}'. Valid options for this node are: [{valid}]."
                    )

                assignment[var_name] = label

            cpt[assignment] = prob

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Format Error: {str(e)}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to set CPT for '{req.node}': {str(e)}") from e

    return {"node": req.node, "status": "CPT assigned successfully"}


@router.post(
    "/utility",
    operation_id="set_utility_table_noflat",
    summary="Set utility table (explicit rows)",
    description="""\
This tool sets the utility table for a UTILITY node (see `UtilityNodeRequest`: only `name`, no `states`—utility is a single number per parent configuration).

**What each piece means**
- **Top-level `node`**: the utility node's `name`. It has **no** `[utility_node, state]` pair in rows—utility nodes do not have discrete states.
- **Parent pairs** `[parent_node, parent_state]`: one pair per parent (arcs must exist parent → this utility node). Values must match each parent's `states` or decision actions.
- **The number** at the end: the payoff (reward positive, cost negative) when all listed parents are in those states.

**Full request example** (graph: `Weather` and `UmbrellaDecision` → `Comfort`; `Weather` has Sunny/Rainy; `UmbrellaDecision` has Take/Leave):

```json
{
  "node": "Comfort",
  "entries": [
    [["Weather", "Sunny"], ["UmbrellaDecision", "Take"], 5],
    [["Weather", "Sunny"], ["UmbrellaDecision", "Leave"], 10],
    [["Weather", "Rainy"], ["UmbrellaDecision", "Take"], 8],
    [["Weather", "Rainy"], ["UmbrellaDecision", "Leave"], -20]
  ]
}
```

Each row is: (Weather state, Umbrella choice) → utility. `Comfort` never appears inside the pairs—only as the top-level `node`.
""",
)
def set_utility_table_noflat(req: UtilityTableRequest):
    try:
        node_id = session.get_id(req.node)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{req.node}' not found in the current network.") from None

    if not session.net.isUtilityNode(node_id):
        raise HTTPException(status_code=400, detail=f"Node '{req.node}' is not a UTILITY node.")

    try:
        u = session.net.utility(req.node)
        node_labels: dict = {}

        for row in req.entries:
            if not row or not isinstance(row[-1], (int, float)):
                raise ValueError(
                    f"Each entry must end with a numeric utility value. "
                    f"Example: [['ParentA', 'State'], ['ParentB', 'State'], 100]. Got: {row[-1] if row else 'empty'}"
                )

            assignment: dict = {}
            for pair in row[:-1]:
                if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
                    raise ValueError(
                        f"Invalid pair format: {pair!r}. Use [node, label]. "
                        f"Note: Do NOT include the utility node '{req.node}' itself in these pairs."
                    )
                var_name, label = str(pair[0]), str(pair[1])

                if var_name == req.node:
                    raise ValueError(
                        f"A utility node cannot depend on its own state. Remove ['{var_name}', '{label}'] from the entry. "
                        f"Utility depends only on parent nodes."
                    )

                if var_name not in node_labels:
                    try:
                        var_id = session.get_id(var_name)
                    except KeyError:
                        raise ValueError(f"Conditioning node '{var_name}' does not exist.") from None

                    if session.net.isUtilityNode(var_id):
                        raise ValueError(
                            f"Node '{var_name}' is a utility node. Utility nodes cannot be parents of other utility nodes."
                        )

                    var = session.net.variable(var_id)
                    node_labels[var_name] = {var.label(i) for i in range(var.domainSize())}

                if label not in node_labels[var_name]:
                    valid = ", ".join(sorted(node_labels[var_name]))
                    raise ValueError(
                        f"Label '{label}' is not valid for parent node '{var_name}'. Valid options: [{valid}]."
                    )

                assignment[var_name] = label

            u[assignment] = row[-1]

    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Data Format Error: {str(e)}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to set utility table for '{req.node}': {e}") from e

    return {"node": req.node, "status": "Utility table assigned successfully"}


@router.get(
    "/chance/{name}",
    operation_id="get_cpt",
    summary="Get CPT",
    description="Read the current CPT of a chance node, including variable order and labels.",
)
def get_cpt(name: Annotated[str, Path(description="Chance node name.")]):
    try:
        node_id = session.get_id(name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{name}' not found") from None

    if not session.net.isChanceNode(node_id):
        raise HTTPException(status_code=400, detail=f"Node '{name}' is not a chance node")

    tensor = session.net.cpt(node_id)
    values = tensor.tolist()

    var_names = [tensor.variable(i).name() for i in range(tensor.nbrDim())]
    variables_info = {}
    for i in range(tensor.nbrDim()):
        var = tensor.variable(i)
        variables_info[var.name()] = [var.label(j) for j in range(var.domainSize())]

    return {
        "node": name,
        "values": values,
        "variables": variables_info,
        "variable_order": var_names,
        "flat_order": "variable_order[0] varies fastest; variable_order[-1] varies slowest",
        "flat_index_order": _flat_index_order(tensor),
    }


@router.get(
    "/utility/{name}",
    operation_id="get_utility_table",
    summary="Get utility table",
    description="Read the current utility table of a utility node.",
)
def get_utility_table(name: Annotated[str, Path(description="Utility node name.")]):
    try:
        node_id = session.get_id(name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{name}' not found") from None

    if not session.net.isUtilityNode(node_id):
        raise HTTPException(status_code=400, detail=f"Node '{name}' is not a utility node")

    tensor = session.net.utility(node_id)
    values = tensor.tolist()

    var_names = [tensor.variable(i).name() for i in range(tensor.nbrDim())]
    variables_info = {}
    for i in range(tensor.nbrDim()):
        var = tensor.variable(i)
        variables_info[var.name()] = [var.label(j) for j in range(var.domainSize())]

    return {
        "node": name,
        "values": values,
        "variables": variables_info,
        "variable_order": var_names,
        "flat_order": "variable_order[0] varies fastest; variable_order[-1] varies slowest",
        "flat_index_order": _flat_index_order(tensor),
    }


def _flat_index_order(tensor) -> list[dict]:
    total_values = 1
    variables = [tensor.variable(i) for i in range(tensor.nbrDim())]
    for var in variables:
        total_values *= var.domainSize()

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
