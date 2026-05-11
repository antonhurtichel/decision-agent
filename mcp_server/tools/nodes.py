from typing import Annotated

import pyagrum as gum
from fastapi import APIRouter, HTTPException, Path

from ..schemas import ChanceNodeRequest, DecisionNodeRequest, UtilityNodeRequest
from ..session import session

router = APIRouter(prefix="/nodes", tags=["nodes"])


@router.post(
    "/chance",
    operation_id="add_chance_node",
    summary="Add chance node",
    description="""\
Create a chance (random) node with named states.

Example body:
{
  "name": "Weather",
  "states": ["Sunny", "Rainy"],
  "description": "Weather conditions"
}""",
)
def add_chance_node(req: ChanceNodeRequest):
    if req.name in session.node_ids:
        raise HTTPException(status_code=400, detail=f"Node '{req.name}' already exists")

    var = gum.LabelizedVariable(req.name, req.description, 0)
    for state in req.states:
        var.addLabel(state)

    node_id = session.net.addChanceNode(var)
    session.node_ids[req.name] = node_id

    return {
        "name": req.name,
        "type": "chance",
        "pyagrum_id": node_id,
        "states": req.states,
    }


@router.post(
    "/decision",
    operation_id="add_decision_node",
    summary="Add decision node",
    description="""\
Create a decision node with available actions.

Example body:
{
  "name": "UmbrellaDecision",
  "states": ["Take", "Leave"],
  "description": "Action chosen before observing outcome"
}""",
)
def add_decision_node(req: DecisionNodeRequest):
    if req.name in session.node_ids:
        raise HTTPException(status_code=400, detail=f"Node '{req.name}' already exists")

    var = gum.LabelizedVariable(req.name, req.description, 0)
    for state in req.states:
        var.addLabel(state)

    node_id = session.net.addDecisionNode(var)
    session.node_ids[req.name] = node_id

    return {
        "name": req.name,
        "type": "decision",
        "pyagrum_id": node_id,
        "states": req.states,
    }


@router.post(
    "/utility",
    operation_id="add_utility_node",
    summary="Add utility node",
    description="""\
Create a utility node used to store payoff/reward.

Example body:
{
  "name": "Comfort",
  "description": "Overall reward"
}""",
)
def add_utility_node(req: UtilityNodeRequest):
    if req.name in session.node_ids:
        raise HTTPException(status_code=400, detail=f"Node '{req.name}' already exists")

    var = gum.LabelizedVariable(req.name, req.description, 1)
    node_id = session.net.addUtilityNode(var)
    session.node_ids[req.name] = node_id

    return {
        "name": req.name,
        "type": "utility",
        "pyagrum_id": node_id,
    }


@router.delete(
    "/{name}",
    operation_id="delete_node",
    summary="Delete node",
    description="Delete a node by name and remove all connected arcs.",
)
def delete_node(name: Annotated[str, Path(description="Node name to delete.")]):
    try:
        node_id = session.get_id(name)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{name}' not found") from None

    session.net.erase(node_id)
    del session.node_ids[name]

    return {"deleted": name}
