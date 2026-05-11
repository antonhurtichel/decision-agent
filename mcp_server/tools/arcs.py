import pyagrum as gum
from fastapi import APIRouter, HTTPException

from ..schemas import ArcRequest
from ..session import session

router = APIRouter(prefix="/arcs", tags=["arcs"])


def _resolve_nodes(parent: str, child: str) -> tuple[int, int]:
    try:
        parent_id = session.get_id(parent)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{parent}' not found") from None

    try:
        child_id = session.get_id(child)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Node '{child}' not found") from None

    return parent_id, child_id


@router.post(
    "/",
    operation_id="add_arc",
    summary="Add arc",
    description="""\
Add a directed arc from parent node to child node.

Example body:
{
  "parent": "Weather",
  "child": "Comfort"
}""",
)
def add_arc(req: ArcRequest):
    parent_id, child_id = _resolve_nodes(req.parent, req.child)

    try:
        session.net.addArc(parent_id, child_id)
    except gum.InvalidArc as e:
        raise HTTPException(status_code=400, detail=f"Invalid arc: {e}") from e
    except gum.DuplicateElement as e:
        raise HTTPException(status_code=400, detail=f"Arc already exists: {e}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"arc": f"{req.parent} → {req.child}"}


@router.delete(
    "/",
    operation_id="delete_arc",
    summary="Delete arc",
    description="""\
Delete a directed arc from parent node to child node.

Example body:
{
  "parent": "Weather",
  "child": "Comfort"
}""",
)
def delete_arc(req: ArcRequest):
    parent_id, child_id = _resolve_nodes(req.parent, req.child)

    try:
        session.net.eraseArc(parent_id, child_id)
    except gum.NotFound as e:
        raise HTTPException(status_code=404, detail=f"Arc not found: {e}") from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"deleted": f"{req.parent} → {req.child}"}
