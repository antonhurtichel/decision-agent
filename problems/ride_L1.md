# Ride-hailing subscription: retention offer

A ride-hailing company (similar to large app-based operators) runs a **subscription** model: customers pay a fixed monthly fee for priority booking, ride credits, and discounts. Market research suggests that without improvements, many current subscribers would switch to competitors.

Management is considering a **retention package** (extra credits, discounts, or priority access) for **existing** subscribers. You must model whether to **make that offer** or **not**, from the company’s perspective.

**Modelling scope.** Treat the cost of launching the offer as **negligible**. If a customer **leaves**, the company’s payoff for that customer is **0** (no gain or loss from churn beyond what is captured below). Payoffs below are **net monetary consequences in euros** for a **single randomly drawn current subscriber**, depending only on whether they **stay** and on their **type**.

The company classifies subscribers into two **latent** types (not observed when choosing the policy for this customer):

- **Good:** frequent use, longer rides, positive contribution to profit if retained.
- **Bad:** infrequent use, short or low-fare rides, heavy use of promotions; costly if retained.

---

## Chronological story (for your diagram)

1. The company chooses whether to **make the retention offer** or **not** (same structural choice for each customer; the customer’s type is not known at this step).
2. **Retention** (stay vs leave) is uncertain and depends on **customer type** and on **whether the offer was made**.
3. **Utility** depends on **retention** and **customer type** as given in the tables below.

---

## Variables (for your influence diagram)

Use at least the following conceptual quantities (you may rename them if you keep the meaning clear):

| Symbol | Role | Interpretation / domain |
|--------|------|-------------------------|
| **O** | Decision | **make_offer** or **no_offer** (retention package). |
| **T** | Uncertainty | Customer type: **good** or **bad**. |
| **R** | Uncertainty | **stay** or **leave**. |
| **U** | Utility | Company payoff in euros for this subscriber (see table). |

---

## Structural dependencies (qualitative)

Your influence diagram should be **consistent** with:

- **Customer type T** has a **prior** over {good, bad} (no parent from **O** in this formulation).
- **Retention R** is **conditionally** dependent on **T** and on the **offer decision O** (probabilities of stay/leave differ by type and by whether an offer is made).
- **Utility U** depends on **R** and **T** only: monetary outcome is determined by whether the customer stays and, if they stay, by whether they are good or bad. If the customer leaves, utility is zero regardless of type.

Do **not** assume the company **observes T** before choosing **O**. Do **not** include a picture of the diagram in your solution write-up for the handout—you should **construct** the graph from this description and the numbers.

**Implementation note (optional):** If you solve the diagram computationally, libraries such as **PyAgrum** support influence diagrams / LIMIDs and standard inference for optimal decisions; plain pen-and-paper expected-utility calculation is also sufficient if it respects the same structure.

---

## Prior on customer type, P(T)

| T | P(T) |
|---|------|
| good | 0.9 |
| bad | 0.1 |

---

## Conditional retention, P(R | T, O)

### If O = make_offer

| R | T = good | T = bad |
|---|----------|---------|
| stay | 0.85 | 0.90 |
| leave | 0.15 | 0.10 |

### If O = no_offer

| R | T = good | T = bad |
|---|----------|---------|
| stay | 0.75 | 0.15 |
| leave | 0.25 | 0.85 |

---

## Utility U (euros)

| R | T = good | T = bad |
|---|----------|---------|
| stay | 100 | −850 |
| leave | 0 | 0 |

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
