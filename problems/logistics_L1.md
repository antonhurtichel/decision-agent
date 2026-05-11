# Automated logistics center

## Context

A large e-commerce company is considering **upgrading its logistics center** with robotic automation. It must **maximize expected net profit** (in millions of euros), trading off efficiency gains against failure risk and, optionally, the cost of reducing uncertainty via a feasibility test.

## Decisions and information (influence-diagram formulation)

The reference model uses **two decision nodes** with the following domains:

1. **T (test / project stage):** the company chooses one of:
   - **`test`** — run the expensive feasibility test on critical components (cost **€10 million**, reflected in the utilities for branches where a test is run).
   - **`no_test`** — skip the test and proceed directly to the implementation decision **I**.
   - **`nothing`** — take **no project-related action**: no test and no new system. Utility is **0**, and realizations of **A** and **C** are irrelevant to the payoff.

2. **I (implementation):** only if the company has **not** chosen **`nothing`** at **T**, it chooses how to upgrade:
   - **Advanced robotic system** (AI-powered automation, robotic arms for sorting and packaging, etc.).
   - **Conventional robotic system** (higher automation but still requiring human labor in some areas).

   There is **no** third “no investment” value on **I** in this formulation: walking away from the project is represented entirely by **T = nothing**.

3. **Test outcome:** if **T = test**, the test outcome is a random variable **R** with values **bad (b)**, **good (g)**, or **excellent (e)**. The probabilities of **R** depend on the *actual* performance of the advanced system (**A**; see below). If **T** is **`no_test`** or **`nothing`**, use the **no-result** / non-informative case consistent with your diagram (e.g. **R** fixed to a dedicated state with probability 1).

4. **Regulatory constraint:** if **T = test** and **R = b**, the company **may not** deploy the advanced system under internal safety and compliance rules. In that information state, **I = advanced** is **inadmissible**; only **I = conventional** remains feasible among the two implementation options.

## Performance chance variables (model assumptions)

Two **independent** performance variables are modeled (separate chance nodes in the influence diagram):

- **C** (outcome *if* the conventional system were deployed): **smooth operation** or **failure**.
- **A** (outcome *if* the advanced system were deployed): **smooth operation**, **minor failure**, or **major failure**.

Economic utility depends on **T**, on **I** when applicable, and on the realizations of **A** and **C**; the tables below give those **net** values in each case (including, where applicable, how the test cost enters the utility function in the course reference material).

### Prior distribution of **C**

| C              | P(C) |
|----------------|------|
| smooth         | 0.95 |
| failure        | 0.05 |

### Prior distribution of **A**

| A              | P(A) |
|----------------|------|
| smooth         | 0.70 |
| minor failure  | 0.20 |
| major failure  | 0.10 |

### Law **P(R | A)** (the test is informative only about the **advanced** system’s performance; applies when **T = test**)

| R (rows) / A (cols) | Smooth | Minor failure | Major failure |
|-----------|--------|---------------|---------------|
| b (bad)   | 0.00   | 0.30          | 0.40          |
| g (good)  | 0.20   | 0.55          | 0.40          |
| e (excellent) | 0.80 | 0.15          | 0.20          |

*(When **A** is smooth, only **g** and **e** have positive probability; they sum to 1.)*

## Utility **U** (millions of €)

Utility depends on **T**, **I**, and the realizations of **A** and **C** (in the reference model, **A** and **C** appear in the table even though only the installed system’s outcome matters economically).

**If T = nothing:** utility is **0** for every combination of **I**, **A**, and **C** (in tabular encodings, **I** may still appear formally but all rows are payoff-equivalent).

**If T = no_test** and **I = advanced:** utility is **150** if **A** is smooth, **−40** if minor failure, **−120** if major failure.

**If T = no_test** and **I = conventional:** utility is **60** if **C** is smooth, **−30** if **C** is failure.

**If T = test** and **I = advanced:** utility is **140** if **A** is smooth, **−50** if minor failure, **−130** if major failure.

**If T = test** and **I = conventional:** utility is **50** if **C** is smooth, **−40** if **C** is failure.

*(These figures match the qualitative savings/costs per scenario and the fixed test cost folded into the “with test” branch in the reference formulation.)*

## Structural dependencies (for the influence diagram)

- **A** and **C** are independent a priori.
- **R** depends on **A** and on **T** (no informative test when **T ≠ test**).
- Temporal order and **information arcs** between decisions and chance nodes should reflect: the decision **T**, then (if **T = test**) **R**, then the decision **I** with the restriction when **R = b**.
- Utility **U** should depend on the relevant decisions and on **A** and **C** as in the table above.

Build an **influence diagram** that faithfully represents **T**, **I**, chance nodes, constraints, and the utility function, and **solve** it (optimal policy and maximum expected utility, or the equivalent required by your course).

## What you are asked to do

Generate the influence diagram of this problem, solve it, and give its optimal policy.

## Required output format

End your response with a JSON code block using exactly this structure (matching pyAgrum's `compute_meu` output):

```json
{
  "meu": <number>,
  "optimal_decisions": {
    "<DecisionNodeName>": [
      {"parents": {"<ParentNode>": "<parent_state>"}, "optimal": "<chosen_state>"},
      ...
    ]
  }
}
```

Rules:
- One entry per (parent context → optimal choice) combination for each decision node.
- Use `"parents": {}` for decision nodes that have no informational parents.
- Include every decision node in the diagram.
- The JSON block must be the last thing in your response.

