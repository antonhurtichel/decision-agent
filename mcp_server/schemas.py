from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class ChanceNodeRequest(BaseModel):
    name: str = Field(description="Unique node name, e.g. 'Weather'.")
    states: list[str] = Field(
        description="Possible labels for this variable, e.g. ['Sunny', 'Rainy'].",
        min_length=1,
    )
    description: str = Field(default="", description="Optional human-readable description.")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Weather",
                "states": ["Sunny", "Rainy"],
                "description": "Weather conditions for the day",
            }
        }
    )


class DecisionNodeRequest(BaseModel):
    name: str = Field(description="Unique node name, e.g. 'UmbrellaDecision'.")
    states: list[str] = Field(
        description="Available actions/choices, e.g. ['Take', 'Leave'].",
        min_length=1,
    )
    description: str = Field(default="", description="Optional human-readable description.")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "UmbrellaDecision",
                "states": ["Take", "Leave"],
                "description": "Decision made before leaving home",
            }
        }
    )


class UtilityNodeRequest(BaseModel):
    name: str = Field(description="Unique node name, e.g. 'Comfort'.")
    description: str = Field(default="", description="Optional human-readable description.")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "Comfort",
                "description": "Overall satisfaction/payoff",
            }
        }
    )


class ArcRequest(BaseModel):
    parent: str = Field(description="Source node name.")
    child: str = Field(description="Target node name.")

    model_config = ConfigDict(
        json_schema_extra={"example": {"parent": "Weather", "child": "Comfort"}}
    )


class CPTRequest(BaseModel):
    node: str = Field(description="Chance node name whose CPT will be assigned.")
    entries: list[list[Any]] = Field(
        description=(
            "Rows in format: [[parent_node, parent_state], ..., [node, node_state], probability]. "
            "Example: [['Season','Summer'], ['Weather','Sunny'], 0.9]"
        ),
        min_length=1,
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "node": "Weather",
                "entries": [
                    [["Season", "Summer"], ["Weather", "Sunny"], 0.9],
                    [["Season", "Summer"], ["Weather", "Rainy"], 0.1],
                    [["Season", "Winter"], ["Weather", "Sunny"], 0.3],
                    [["Season", "Winter"], ["Weather", "Rainy"], 0.7],
                ],
            }
        }
    )


class UtilityTableRequest(BaseModel):
    node: str = Field(description="Utility node name whose table will be assigned.")
    entries: list[list[Any]] = Field(
        description=(
            "Rows in format: [[parent_node, parent_state], ..., utility_value]. "
            "Do not include the utility node itself."
        ),
        min_length=1,
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "node": "Comfort",
                "entries": [
                    [["Weather", "Sunny"], ["UmbrellaDecision", "Take"], 5],
                    [["Weather", "Sunny"], ["UmbrellaDecision", "Leave"], 10],
                    [["Weather", "Rainy"], ["UmbrellaDecision", "Take"], 8],
                    [["Weather", "Rainy"], ["UmbrellaDecision", "Leave"], -20],
                ],
            }
        }
    )


class BuildGraphRequest(BaseModel):
    chance_nodes: list[ChanceNodeRequest] = Field(default_factory=list, description="Chance nodes to create.")
    decision_nodes: list[DecisionNodeRequest] = Field(default_factory=list, description="Decision nodes to create.")
    utility_nodes: list[UtilityNodeRequest] = Field(default_factory=list, description="Utility nodes to create.")
    arcs: list[ArcRequest] = Field(default_factory=list, description="Directed arcs to add (all referenced nodes must be declared above).")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "chance_nodes": [
                    {"name": "Season", "states": ["Summer", "Winter"]},
                    {"name": "Weather", "states": ["Sunny", "Rainy"]},
                ],
                "decision_nodes": [
                    {"name": "Umbrella", "states": ["Take", "Leave"]},
                ],
                "utility_nodes": [
                    {"name": "Comfort"},
                ],
                "arcs": [
                    {"parent": "Season", "child": "Weather"},
                    {"parent": "Weather", "child": "Comfort"},
                    {"parent": "Umbrella", "child": "Comfort"},
                ],
            }
        }
    )


class CPTFlatRequest(BaseModel):
    node: str = Field(description="Chance node name whose CPT will be assigned.")
    values: list[float] = Field(
        description=(
            "Flat list of probabilities in canonical tensor order. "
            "Call `get_cpt` first to obtain `variable_order` and `variables`; "
            "the first variable in `variable_order` varies fastest, the last varies slowest. "
            "Example: variable_order=[Weather, Season], Weather=[Sunny,Rainy], Season=[Summer,Winter] "
            "-> values=[P(Sun|Sum), P(Rain|Sum), P(Sun|Win), P(Rain|Win)]."
        ),
        min_length=1,
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "node": "Weather",
                "values": [0.9, 0.1, 0.3, 0.7],
            }
        }
    )


class UtilityFlatRequest(BaseModel):
    node: str = Field(description="Utility node name whose table will be assigned.")
    values: list[float] = Field(
        description=(
            "Flat list of utility values in canonical tensor order. "
            "Call `get_utility_table` first to obtain `variable_order` and `variables`; "
            "the first variable in `variable_order` varies fastest, the last varies slowest. "
            "Example: variable_order=[Weather, Umbrella], Weather=[Sunny,Rainy], Umbrella=[Take,Leave] "
            "-> values=[U(Sun,Take), U(Rain,Take), U(Sun,Leave), U(Rain,Leave)]."
        ),
        min_length=1,
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "node": "Comfort",
                "values": [5, 8, 10, -20],
            }
        }
    )


class FlatTablesBatchRequest(BaseModel):
    cpts: list[CPTFlatRequest] = Field(
        default_factory=list,
        description=(
            "Chance-node CPTs to assign in flat pyAgrum tensor order. "
            "Use the `cpt_layouts` returned by `build_graph` or `get_cpt` flat_index_order."
        ),
    )
    utilities: list[UtilityFlatRequest] = Field(
        default_factory=list,
        description=(
            "Utility-node tables to assign in flat pyAgrum tensor order. "
            "Use the `utility_layouts` returned by `build_graph` or `get_utility_table` flat_index_order."
        ),
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cpts": [
                    {"node": "Season", "values": [0.6, 0.4]},
                    {"node": "Weather", "values": [0.9, 0.1, 0.3, 0.7]},
                ],
                "utilities": [
                    {"node": "Comfort", "values": [5, 8, 10, -20]},
                ],
            }
        }
    )


class NoflatTablesBatchRequest(BaseModel):
    cpts: list[CPTRequest] = Field(
        default_factory=list,
        description="Chance-node CPTs to assign using explicit per-row state assignments.",
    )
    utilities: list[UtilityTableRequest] = Field(
        default_factory=list,
        description="Utility-node tables to assign using explicit per-row state assignments.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cpts": [
                    {
                        "node": "Weather",
                        "entries": [
                            [["Season", "Summer"], ["Weather", "Sunny"], 0.9],
                            [["Season", "Summer"], ["Weather", "Rainy"], 0.1],
                        ],
                    },
                ],
                "utilities": [
                    {
                        "node": "Comfort",
                        "entries": [
                            [["Weather", "Sunny"], ["UmbrellaDecision", "Take"], 5],
                            [["Weather", "Rainy"], ["UmbrellaDecision", "Leave"], -20],
                        ],
                    },
                ],
            }
        }
    )


class MEURequest(BaseModel):
    evidence: Optional[dict[str, str]] = Field(
        default=None,
        description="Optional observed evidence map: {node_name: state_label}.",
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"evidence": {"Season": "Winter"}}}
    )


class PosteriorRequest(BaseModel):
    node: str = Field(description="Chance node name to query.")
    evidence: Optional[dict[str, str]] = Field(
        default=None,
        description="Optional observed evidence map: {node_name: state_label}.",
    )

    model_config = ConfigDict(
        json_schema_extra={"example": {"node": "Weather", "evidence": {"Season": "Winter"}}}
    )
