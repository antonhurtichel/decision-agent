# problems

Benchmark problems for the LLM decision reasoning agent. Each problem is a paired set of files:

| File | Description |
|------|-------------|
| `<id>.md` | Natural-language problem statement sent as the agent prompt. |
| `<id>_sol.json` | Reference solution used by the experiment runner to score the agent. |

## Current problems

| ID | Difficulty | Description |
|----|------------|-------------|
| `ride_L1` | Easy | Ride-sharing dispatch decision under uncertain demand. |
| `oil_L1` | Medium | Oil field purchase with optional geological porosity test. |
| `logistics_L1` | Hard | Logistics system upgrade with test-and-invest decisions. |
| `logistics_L2` | Hardest | Extended logistics problem with additional chance and decision nodes. |

Difficulty ranking: `logistics_L2` > `logistics_L1` > `oil_L1` > `ride_L1`

## Problem file format (`.md`)

Each `.md` file is a self-contained natural-language description of an influence diagram / LIMID problem. It includes:

- Description of the decision context.
- Chance nodes with states and prior probabilities.
- Decision nodes with available actions.
- Conditional probability tables (CPTs).
- Utility structure.
- Any information arcs (what each decision observes).

The file is sent verbatim as the user query to the agent during experiments.

## Solution file format (`_sol.json`)

```json
{
  "_comment": "Human-readable note about the solution.",
  "meu": 721.0,
  "meu_tolerance": 1.0,
  "check_type": "strict",
  "required_policies": [
    {"node": "T", "parents_include": {},           "optimal": "not_do"},
    {"node": "B", "parents_include": {"T": "not_do"}, "optimal": "buy"},
    {"node": "B", "parents_include": {"R": "pass"},   "optimal": "buy"},
    {"node": "B", "parents_include": {"R": "fail"},   "optimal": "not_buy"}
  ],
  "_derivation": {
    "EU_not_do_buy": 721.0,
    ...
  }
}
```

| Field | Description |
|-------|-------------|
| `meu` | Expected MEU for the optimal policy. |
| `meu_tolerance` | Acceptable absolute error for the MEU score. |
| `check_type` | `"strict"`: all required policies must match exactly. |
| `required_policies` | List of decision rules to verify. Each entry specifies a decision `node`, the relevant `parents_include` context, and the `optimal` action. |
| `_derivation` | Optional analytic breakdown used to verify the solution manually. Not used by the scorer. |

## Scoring

The experiment runner compares the agent's answer against `_sol.json` and assigns a score:

| Score | Meaning |
|-------|---------|
| `1.0` | Correct MEU and all required policies match. |
| `0.9` | Correct MEU, 1 policy wrong out of 5. |
| `0.75` | Correct MEU, half the policies wrong. |
| `0.6` | Correct MEU, only 1 policy correct out of 5. |
| `0.0` | Incorrect MEU. |

## Adding a new problem

1. Create `problems/<id>.md` with the problem statement.
2. Create `problems/<id>_sol.json` with `meu`, `meu_tolerance`, `check_type`, and `required_policies`.
3. The experiment runner will pick it up automatically (it reads all `problems/*.md` files).
