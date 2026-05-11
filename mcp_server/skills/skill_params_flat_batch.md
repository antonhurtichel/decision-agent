# Parameter Tools — Flat Batch

Use `set_tables_flat_batch` to assign all flat CPTs and utility tables in one
request after the graph is built.

Prefer the `cpt_layouts` and `utility_layouts` returned by `build_graph`; they
include `flat_index_order`, which maps each array index to the exact assignment.

After the call, verify every returned `interpreted_values` entry before running
`compute_meu`. If a table is wrong, call `set_tables_flat_batch` again with the
corrected values.
