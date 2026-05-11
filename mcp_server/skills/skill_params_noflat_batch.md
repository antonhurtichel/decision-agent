# Parameter Tools — Explicit Rows Batch

Use `set_tables_noflat_batch` to assign multiple explicit-row CPTs and utility
tables in one request.

The request has:
- `cpts`: items accepted by `set_cpt_noflat`
- `utilities`: items accepted by `set_utility_table_noflat`

This is best after the full graph structure exists. If a batch request fails,
inspect the error, fix the malformed table, and verify the graph state before
continuing.
