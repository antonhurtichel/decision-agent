from typing import Any

import pyagrum as gum
from fastapi import APIRouter, HTTPException

from ..schemas import MEURequest, PosteriorRequest
from ..session import session

router = APIRouter(prefix="/inference", tags=["inference"])


def _extract_policy(ie: gum.ShaferShenoyLIMIDInference, dec_name: str, dec_id: int) -> list:
    """Return the optimal policy for a decision node as a list of entries.

    [{"parents": {"ParentA": "state"}, "optimal": "chosen_state"}, ...]
    When the decision has no parents the list contains a single entry with empty parents.
    """
    tensor = ie.optimalDecision(dec_name)

    policy: dict[str, dict] = {}
    for inst in tensor.loopIn():
        if tensor.get(inst) < 0.5:
            continue
        parent_states: dict[str, str] = {}
        dec_state: str | None = None
        for i in range(tensor.nbrDim()):
            var = tensor.variable(i)
            label = var.label(inst[var.name()])
            if var.name() == dec_name:
                dec_state = label
            else:
                parent_states[var.name()] = label
        key = str(sorted(parent_states.items()))
        policy[key] = {"parents": parent_states, "optimal": dec_state}

    return list(policy.values())


def _build_inference(evidence: dict[str, str] | None) -> gum.ShaferShenoyLIMIDInference:
    ie = gum.ShaferShenoyLIMIDInference(session.net)

    if evidence:
        for node_name, state_label in evidence.items():
            if node_name not in session.node_ids:
                raise HTTPException(
                    status_code=404,
                    detail=f"Evidence node '{node_name}' not found",
                )
            ie.addEvidence(node_name, state_label)

    return ie


@router.post(
    "/meu",
    operation_id="compute_meu",
    summary="Compute MEU",
    description="""\
Compute Maximum Expected Utility (MEU).

Runs LIMID inference and returns the MEU value plus optimal decision policies
for each decision node.

Example body without evidence:
{
  "evidence": {}
}

Example body with evidence:
{
  "evidence": {"Season": "Winter"}
}""",
)
def compute_meu(req: MEURequest):
    try:
        ie = _build_inference(req.evidence)
        ie.makeInference()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Inference failed: {e}") from e

    meu_value: Any = ie.MEU()

    optimal_decisions: dict[str, list] = {}
    for node_id in session.net.nodes():
        if session.net.isDecisionNode(node_id):
            node_name = session.net.variable(node_id).name()
            try:
                policy = _extract_policy(ie, node_name, node_id)
                optimal_decisions[node_name] = policy
            except Exception:
                optimal_decisions[node_name] = []

    return {
        "meu": float(meu_value["mean"]) if isinstance(meu_value, dict) else float(meu_value),
        "meu_variance": float(meu_value["variance"]) if isinstance(meu_value, dict) else None,
        "optimal_decisions": optimal_decisions,
    }


@router.post(
    "/posterior",
    operation_id="compute_posterior",
    summary="Compute posterior",
    description="""\
Compute posterior probabilities for one chance node given optional evidence.

Example body:
{
  "node": "Weather",
  "evidence": {"Season": "Winter"}
}""",
)
def compute_posterior(req: PosteriorRequest):
    try:
        node_id = session.get_id(req.node)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{req.node}' not found") from None

    if not session.net.isChanceNode(node_id):
        raise HTTPException(status_code=400, detail=f"Node '{req.node}' is not a chance node")

    try:
        ie = _build_inference(req.evidence)
        ie.makeInference()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Inference failed: {e}") from e

    posterior = ie.posterior(req.node)
    var = session.net.variable(node_id)
    distribution = {var.label(i): float(posterior[{req.node: var.label(i)}]) for i in range(var.domainSize())}

    return {
        "node": req.node,
        "distribution": distribution,
    }
