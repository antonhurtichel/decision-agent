# Parameter Tools — Explicit Rows

Use explicit-row parameter tools when readability is more important than compact
payloads.

For `set_cpt_noflat`, every row ends with a probability and includes parent
assignments plus the chance node assignment:

```json
[["Parent", "State"], ["ChanceNode", "ChanceState"], 0.7]
```

For `set_utility_table_noflat`, every row ends with a utility value and includes
only parent assignments. Do not include the utility node itself in the row.

Check that probabilities sum to 1.0 for every fixed parent configuration before
running `compute_meu`.
