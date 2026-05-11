# Node/Arc Tools — Granular

Use the granular node and arc tools when you need step-by-step control over the
diagram structure.

Build order:
1. Add all chance, decision, and utility nodes.
2. Add all arcs only after every referenced node exists.
3. Inspect the graph if any structural assumption is uncertain.

Available operations:
- `add_chance_node`
- `add_decision_node`
- `add_utility_node`
- `delete_node`
- `add_arc`
- `delete_arc`

Utility nodes cannot be parents. The graph must remain acyclic.
