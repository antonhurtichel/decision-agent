from fastapi import APIRouter

from ..session import session

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get(
    "/",
    operation_id="get_graph",
    summary="Get graph",
    description="Return the current influence diagram state (nodes, arcs, CPTs and utilities).",
)
def get_graph():
    return session.graph_state()


@router.delete(
    "/",
    operation_id="reset_graph",
    summary="Reset graph",
    description="Delete all nodes and arcs, leaving an empty influence diagram.",
)
def reset_graph():
    session.reset()
    return {"status": "Graph reset"}
