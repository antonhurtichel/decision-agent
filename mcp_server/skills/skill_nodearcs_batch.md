# Node/Arc Tools — Batch

Use `build_graph` to create the whole diagram structure in one call.

Include all chance nodes, decision nodes, utility nodes, and arcs in the request
whenever possible. The response includes CPT and utility layouts that are useful
for parameter tools, especially flat parameter modes.

Do not run parameter or inference tools until the returned structure matches the
problem statement. Rebuild only when nodes, states, or arcs are wrong.
