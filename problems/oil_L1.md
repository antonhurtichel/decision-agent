# Oil field purchase under optional porosity test

An oil company is deciding whether to **buy** an oil field. The true **quality** of the field is uncertain: it may be **high**, **medium**, or **low**. The firm is willing to pay more (in expectation) when quality is higher, but it does not observe quality directly before choosing whether to buy.

Before the purchase decision, the company may choose whether to run a **geological porosity test**. The test has a cost that is already reflected in the **utility** figures below (utilities are net of that cost when the test is performed). If the test is run, its outcome is **pass** or **fail**:

- **Pass:** reservoir porosity is at least 15% (interpreted as favorable oil potential).
- **Fail:** porosity is below 15%.

The test is **imperfect**: pass/fail probabilities depend on the true quality. If the test is **not** run, there is no informative test outcome to observe.

**Chronological order**

1. Decide whether to **perform the test** or **not**.
2. If the test is performed, observe **pass** or **fail**; if it is not performed, there is no such observation (your model should represent this information structure correctly—e.g. with a dedicated “no result” state for the report, or an equivalent device).
3. Decide whether to **buy** the field or **not buy** it.

Utilities depend on: whether the test was run, whether the field is bought, and the **true** quality of the field (which remains uncertain and affects the economic outcome).

---

## Variables (for your diagram)

Use at least the following conceptual quantities (you may use the suggested names or equivalent ones):

| Symbol | Role | Interpretation / domain |
|--------|------|-------------------------|
| **T** | Decision | Perform the porosity test (**do**) or skip it (**not_do**). |
| **R** | Uncertainty | Test **pass**, **fail**, or **no_results** (only the latter is appropriate when the test is skipped). |
| **Q** | Uncertainty | True field quality: **high**, **medium**, **low**. |
| **B** | Decision | **buy** or **not_buy** the field. |
| **U** | Utility | Numerical payoff (see table below). |

---

## Structural dependencies (qualitative)

Your influence diagram (or LIMID, if you use limited memory explicitly) should be **consistent** with:

- **True quality Q** affects both the **economic consequence** of buying and the **conditional distribution** of the test outcome when the test is run.
- **Whether the test is run (T)** determines whether **R** can be **pass** or **fail**, or must reflect **no observation** (e.g. **no_results**).
- The **purchase decision B** may depend on **T** and on **R** when a test was run (information available at the time of the second decision).
- **Utility U** depends on **T**, **B**, and **Q** as specified by the numeric table (and on nothing else in this problem).

You must **not** assume that the decision-maker observes **Q** before choosing **B**. Do not draw the diagram for the students in this handout; they should construct it from this description and the tables.

---

## Prior on field quality, P(Q)

| Q | P(Q) |
|---|------|
| high | 0.35 |
| medium | 0.45 |
| low | 0.20 |

---

## Likelihood of test result given quality, P(R = pass or fail | Q)

(These probabilities apply when the test **is** performed. You must combine them with your representation of **T** and **no_results** so that the model is coherent.)

| P(R \| Q) | high | medium | low |
|-----------|------|--------|-----|
| pass | 0.95 | 0.70 | 0.15 |
| fail | 0.05 | 0.30 | 0.85 |

---

## Utility table U(T, B, Q)

All values are in the same utility units. Rows **do** / **not_do** refer to performing or skipping the test.

| T | B | Q | U |
|---|---|---|-----|
| do | buy | high | 1220 |
| do | buy | medium | 600 |
| do | buy | low | -30 |
| do | not_buy | high | 320 |
| do | not_buy | medium | 320 |
| do | not_buy | low | 320 |
| not_do | buy | high | 1250 |
| not_do | buy | medium | 630 |
| not_do | buy | low | 0 |
| not_do | not_buy | high | 350 |
| not_do | not_buy | medium | 350 |
| not_do | not_buy | low | 350 |

---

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
