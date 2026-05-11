# Redesign of an automated logistics hub

## Situation

An e-commerce company wants to overhaul its main logistics hub to absorb forecast growth over the coming years. Management wants to choose a strategy that maximizes the project’s **expected net payoff** (in millions of euros), but there is technical uncertainty about the actual performance of the most ambitious solution.

Before committing investment, the company can commission an **intensive technical assessment** of the critical components of the most advanced system. That assessment costs money and slightly delays the project, but it can yield useful information for the decision.

The initial decision allows three mutually exclusive courses of action:

- commission the technical assessment;
- proceed without that additional assessment;
- not pursue the project.

If the company does not abandon the project, it must later choose **one of two automation configurations**:

- an **advanced** solution, based on intensive robotic automation and greater operational autonomy;
- a **conventional** solution, more conservative, with lower potential upside but also lower technical exposure.

If the assessment was commissioned beforehand, its outcome is known **before** choosing which system to deploy.

## Available technical information

### 1. Expected performance of the conventional alternative

In comparable rollouts by other companies, the conventional version finished its first year of operation:

- **without material incidents** in 95 out of 100 cases;
- with a **serious operational failure** in 5 out of 100 cases.

### 2. Expected performance of the advanced alternative

In comparable projects with advanced automation, first-year behavior was classified into three categories:

- **smooth operation** in 70 out of 100 cases;
- **moderate incident** in 20 out of 100 cases;
- **severe incident** in 10 out of 100 cases.

### 3. What the technical assessment provides

The assessment only aims to anticipate the performance of the **advanced** alternative. When commissioned, the final report issues one of these three diagnoses:

- **unfavorable**;
- **acceptable**;
- **very favorable**.

From past projects where this assessment was performed and the actual behavior of the advanced system was later observed, the following is known:

- when the system would have ended up with **smooth operation**, the report was:
  - unfavorable in 0 out of 100 cases,
  - acceptable in 20 out of 100,
  - very favorable in 80 out of 100;
- when the system would have ended up with a **moderate incident**, the report was:
  - unfavorable in 30 out of 100 cases,
  - acceptable in 55 out of 100,
  - very favorable in 15 out of 100;
- when the system would have ended up with a **severe incident**, the report was:
  - unfavorable in 40 out of 100 cases,
  - acceptable in 40 out of 100,
  - very favorable in 20 out of 100.

If the company does not commission the assessment, that report simply does not exist.

## Internal compliance rule

The risk committee has set a rule: **if the technical report is unfavorable, the company may not authorize deployment of the advanced solution**. In that case, if the company still wants to proceed, only the conventional option remains available.

## Economic impact

All amounts are in **millions of euros** and should be interpreted as the net project outcome.

### If the company does not pursue the project

The net outcome is **0**.

### If the advanced solution is deployed without a prior assessment

The project yields:

- **+150** if the first year is smooth operation;
- **−40** if a moderate incident occurs;
- **−120** if a severe incident occurs.

### If the conventional solution is deployed without a prior assessment

The project yields:

- **+60** if it operates without material incidents;
- **−30** if a serious operational failure occurs.

### Cost of the technical assessment

Commissioning the assessment entails a fixed cost of **10 million**. That cost must be included in the final outcome of any alternative that goes through the assessment, regardless of which system is ultimately deployed.

### If the advanced solution is deployed after the assessment

The economic outcome of the advanced system is the same as without the assessment, but net of the assessment cost. Therefore, total net payoff becomes:

- **+140** if the first year is smooth;
- **−50** if a moderate incident occurs;
- **−130** if a severe incident occurs.

### If the conventional solution is deployed after the assessment

The assessment cost must be deducted here as well. Total net payoff becomes:

- **+50** if there are no material incidents;
- **−40** if a serious failure occurs.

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
