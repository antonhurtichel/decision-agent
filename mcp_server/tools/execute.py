import pathlib
import subprocess
import sys
import tempfile

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class ExecuteRequest(BaseModel):
    code: str
    """
    Python code using pyAgrum to build and solve an influence diagram.
    Must print results to stdout (MEU, optimal policy, etc.).
    Only pyagrum, numpy, math, json, itertools imports are allowed.
    """
    timeout: int = 30


class ExecuteResponse(BaseModel):
    stdout: str
    stderr: str
    exit_code: int


@router.post("/execute", operation_id="execute_code", response_model=ExecuteResponse)
def execute_code(req: ExecuteRequest) -> ExecuteResponse:
    """
    Execute Python code that uses pyAgrum to build and solve an influence diagram (LIMID).
    The code must print results to stdout. Returns stdout, stderr, and exit_code.

    ─── PYAGRUM API CHEAT SHEET ────────────────────────────────────────────────

    ## 1. Create the diagram and add nodes

    ```python
    import pyagrum as gum
    limid = gum.InfluenceDiagram()

    # Chance node: LabelizedVariable(name, description, [list_of_states])
    T = limid.addChanceNode(gum.LabelizedVariable('T', 'T', ['good', 'bad']))

    # Decision node: same constructor as chance node
    O = limid.addDecisionNode(gum.LabelizedVariable('O', 'O', ['make_offer', 'no_offer']))

    # Utility node: LabelizedVariable(name, description, 1)  ← size=1, not a list
    U = limid.addUtilityNode(gum.LabelizedVariable('U', 'U', 1))
    ```

    ## 2. Add arcs (always by name string)

    ```python
    limid.addArc('T', 'R')   # T → R
    limid.addArc('O', 'U')   # O → U
    ```

    ## 3. Set CPTs for chance nodes

    ```python
    # No parents → fillWith([p_state0, p_state1, ...])
    limid.cpt('T').fillWith([0.9, 0.1])

    # With parents → index by dict {parent_name: parent_state_label}, assign list of probs
    # The list order must match the states defined for this node
    limid.cpt('R')[{'O': 'make_offer', 'T': 'good'}] = [0.85, 0.15]   # [P(stay), P(leave)]
    limid.cpt('R')[{'O': 'make_offer', 'T': 'bad'}]  = [0.90, 0.10]
    limid.cpt('R')[{'O': 'no_offer',   'T': 'good'}] = [0.75, 0.25]
    limid.cpt('R')[{'O': 'no_offer',   'T': 'bad'}]  = [0.15, 0.85]
    ```

    ## 4. Set utility tables  ← values are SCALARS, never lists

    ```python
    # Index by dict of parent states, assign a plain number (int or float)
    limid.utility('U')[{'R': 'stay',  'T': 'good'}] = 100
    limid.utility('U')[{'R': 'stay',  'T': 'bad'}]  = -850
    limid.utility('U')[{'R': 'leave', 'T': 'good'}] = 0
    limid.utility('U')[{'R': 'leave', 'T': 'bad'}]  = 0
    # ⚠ WRONG: = [100]  or  = [[100]]  → raises IndexError
    ```

    ## 5. Run inference

    ```python
    ie = gum.ShaferShenoyLIMIDInference(limid)
    ie.makeInference()
    meu = ie.MEU()['mean']   # MEU() returns {'mean': float, 'variance': float}
    ```

    ## 6. Iterate decision nodes and extract optimal policy

    ```python
    # Correct: iterate node IDs via limid.nodes(), check type, get name via limid.variable()
    for node_id in limid.nodes():
        if limid.isDecisionNode(node_id):
            dec_name = limid.variable(node_id).name()
            tensor = ie.optimalDecision(dec_name)   # returns a Potential, not a string!
            # Iterate over all instantiations; keep those where value >= 0.5
            for inst in tensor.loopIn():
                if tensor.get(inst) < 0.5:
                    continue
                parent_states = {}
                dec_state = None
                for i in range(tensor.nbrDim()):
                    var = tensor.variable(i)
                    label = var.label(inst[var.name()])   # inst[var.name()] is an int index
                    if var.name() == dec_name:
                        dec_state = label
                    else:
                        parent_states[var.name()] = label
                print(f"  {dec_name}: given {parent_states} → {dec_state}")
    ```

    ## 7. Inspect a variable's states

    ```python
    var = limid.variable(node_id)          # or limid.variable(limid.idFromName('T'))
    var.name()                             # → 'T'
    var.domainSize()                       # → 2
    var.label(0)                           # → 'good'   (NOT .modality())
    [var.label(i) for i in range(var.domainSize())]   # → ['good', 'bad']
    ```

    ## 8. Node type checks

    ```python
    limid.isChanceNode(node_id)            # bool
    limid.isDecisionNode(node_id)          # bool
    limid.isUtilityNode(node_id)           # bool
    limid.idFromName('T')                  # name → int id
    limid.names()                          # list of all node name strings
    limid.nodes()                          # list of all node int ids
    ```

    ─── COMMON MISTAKES ────────────────────────────────────────────────────────

    ❌ limid.decisionNodes()          → AttributeError (method does not exist)
    ✓  for id in limid.nodes(): if limid.isDecisionNode(id)

    ❌ var.modality(i)                → AttributeError
    ✓  var.label(i)

    ❌ limid.utility('U')[{...}] = [100]   → IndexError (shape mismatch)
    ✓  limid.utility('U')[{...}] = 100    (plain scalar)

    ❌ ie.optimalDecision('O')  used as a string
    ✓  it returns a Potential; iterate with .loopIn() to extract the policy

    ❌ limid.cpt('T')[0] = 0.9        → use fillWith for no-parent nodes
    ✓  limid.cpt('T').fillWith([0.9, 0.1])

    ─── COMPLETE WORKED EXAMPLE ────────────────────────────────────────────────

    ```python
    import pyagrum as gum

    limid = gum.InfluenceDiagram()

    # Nodes
    T = limid.addChanceNode(gum.LabelizedVariable('T', 'T', ['good', 'bad']))
    O = limid.addDecisionNode(gum.LabelizedVariable('O', 'O', ['make_offer', 'no_offer']))
    R = limid.addChanceNode(gum.LabelizedVariable('R', 'R', ['stay', 'leave']))
    U = limid.addUtilityNode(gum.LabelizedVariable('U', 'U', 1))

    # Arcs
    limid.addArc('O', 'R')
    limid.addArc('T', 'R')
    limid.addArc('T', 'U')
    limid.addArc('R', 'U')
    limid.addArc('O', 'U')

    # CPTs
    limid.cpt('T').fillWith([0.9, 0.1])
    limid.cpt('R')[{'O': 'make_offer', 'T': 'good'}] = [0.85, 0.15]
    limid.cpt('R')[{'O': 'make_offer', 'T': 'bad'}]  = [0.90, 0.10]
    limid.cpt('R')[{'O': 'no_offer',   'T': 'good'}] = [0.75, 0.25]
    limid.cpt('R')[{'O': 'no_offer',   'T': 'bad'}]  = [0.15, 0.85]

    # Utility (scalars, not lists)
    limid.utility('U')[{'R': 'stay',  'T': 'good'}] = 100
    limid.utility('U')[{'R': 'stay',  'T': 'bad'}]  = -850
    limid.utility('U')[{'R': 'leave', 'T': 'good'}] = 0
    limid.utility('U')[{'R': 'leave', 'T': 'bad'}]  = 0

    # Inference
    ie = gum.ShaferShenoyLIMIDInference(limid)
    ie.makeInference()
    print(f"MEU: {ie.MEU()['mean']:.4f}")

    # Optimal policy for each decision node
    for node_id in limid.nodes():
        if limid.isDecisionNode(node_id):
            dec_name = limid.variable(node_id).name()
            tensor = ie.optimalDecision(dec_name)
            for inst in tensor.loopIn():
                if tensor.get(inst) < 0.5:
                    continue
                parent_states, dec_state = {}, None
                for i in range(tensor.nbrDim()):
                    var = tensor.variable(i)
                    label = var.label(inst[var.name()])
                    if var.name() == dec_name:
                        dec_state = label
                    else:
                        parent_states[var.name()] = label
                print(f"  {dec_name}: given {parent_states} → {dec_state}")
    ```
    """
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
        f.write(req.code)
        tmp_path = pathlib.Path(f.name)

    try:
        result = subprocess.run(
            [sys.executable, str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=req.timeout,
        )
        return ExecuteResponse(
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
        )
    except subprocess.TimeoutExpired:
        return ExecuteResponse(
            stdout="",
            stderr=f"Execution timed out after {req.timeout}s",
            exit_code=1,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
