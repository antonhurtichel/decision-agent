# Coding Tool

Use `execute_code` to solve the full decision problem in a single isolated
Python execution.

Write self-contained pyAgrum code that:
1. Creates the influence diagram.
2. Adds nodes and arcs.
3. Fills all CPTs and utility tables.
4. Runs inference.
5. Prints the MEU and optimal policy.

The tool is stateless: it does not read or update the MCP graph session.
Use stdout, stderr, and exit code to debug and retry.
