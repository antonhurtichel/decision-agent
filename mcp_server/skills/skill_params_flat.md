# Parameter Tools — Flat

Use flat parameter tools when you want compact CPT and utility assignments.

Before calling `set_cpt_flat` or `set_utility_table_flat`, read the layout from
`build_graph`, `get_cpt`, or `get_utility_table`. The `values` array must follow
the pyAgrum order: `variable_order[0]` varies fastest and the last variable
varies slowest.

Always read `interpreted_values` in the response. If values landed under the
wrong assignment, call the same setter again with reordered values.
