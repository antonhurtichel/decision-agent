"""Capability flags, tool filtering, and skill composition."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

_SHARED_IDS: frozenset[str] = frozenset({
    "get_cpt", "get_utility_table",
    "compute_meu", "compute_posterior",
    "get_graph", "reset_graph",
})
_NODEARCS_GRANULAR_IDS: frozenset[str] = frozenset({
    "add_chance_node", "add_decision_node", "add_utility_node", "delete_node",
    "add_arc", "delete_arc",
})
_NODEARCS_BATCH_IDS: frozenset[str] = frozenset({"build_graph"})
_PARAMS_NOFLAT_IDS: frozenset[str] = frozenset({"set_cpt_noflat", "set_utility_table_noflat"})
_PARAMS_NOFLAT_BATCH_IDS: frozenset[str] = frozenset({"set_tables_noflat_batch"})
_PARAMS_FLAT_IDS: frozenset[str] = frozenset({
    "set_cpt_flat",
    "set_utility_table_flat",
})
_PARAMS_FLAT_BATCH_IDS: frozenset[str] = frozenset({
    "set_tables_flat_batch",
})
_CODING_IDS: frozenset[str] = frozenset({"execute_code"})

_CAPABILITY_SKILL_KEYS: tuple[str, ...] = (
    "nodearcs_granular",
    "nodearcs_batch",
    "params_noflat",
    "params_noflat_batch",
    "params_flat",
    "params_flat_batch",
)


class SessionFlags(BaseModel):
    nodearcs_granular: bool = False
    nodearcs_batch: bool = False
    params_noflat: bool = False
    params_noflat_batch: bool = False
    params_flat: bool = False
    params_flat_batch: bool = False
    coding: bool = False
    skill: bool = False


@dataclass(frozen=True)
class ResolvedCapabilities:
    flags: SessionFlags
    params_ids: frozenset[str]
    nodearcs_ids: frozenset[str]
    coding_ids: frozenset[str]
    diagram_tools_active: bool
    uses_any_tool: bool
    warning: str | None

    @property
    def metadata(self) -> dict[str, Any]:
        return {
            **self.flags.model_dump(),
            "tools_enabled": self.uses_any_tool,
            "tool_warning": self.warning,
        }

    @property
    def tool_ids(self) -> frozenset[str]:
        if not self.diagram_tools_active:
            diagram_ids = frozenset()
        else:
            diagram_ids = _SHARED_IDS | self.params_ids | self.nodearcs_ids
        return diagram_ids | self.coding_ids


def resolve_capabilities(flags: SessionFlags) -> ResolvedCapabilities:
    params_ids: set[str] = set()
    if flags.params_noflat:
        params_ids |= _PARAMS_NOFLAT_IDS
    if flags.params_noflat_batch:
        params_ids |= _PARAMS_NOFLAT_BATCH_IDS
    if flags.params_flat:
        params_ids |= _PARAMS_FLAT_IDS
    if flags.params_flat_batch:
        params_ids |= _PARAMS_FLAT_BATCH_IDS

    nodearcs_ids: set[str] = set()
    if flags.nodearcs_granular:
        nodearcs_ids |= _NODEARCS_GRANULAR_IDS
    if flags.nodearcs_batch:
        nodearcs_ids |= _NODEARCS_BATCH_IDS

    diagram_tools_active = bool(nodearcs_ids and params_ids)
    coding_ids = _CODING_IDS if flags.coding else frozenset()
    uses_any_tool = bool(coding_ids or diagram_tools_active)
    warning = None
    if not uses_any_tool:
        warning = (
            "No coding flag and no complete nodearcs_* + params_* combination were provided; "
            "this session will run without tools."
        )

    return ResolvedCapabilities(
        flags=flags,
        params_ids=frozenset(params_ids),
        nodearcs_ids=frozenset(nodearcs_ids),
        coding_ids=frozenset(coding_ids),
        diagram_tools_active=diagram_tools_active,
        uses_any_tool=uses_any_tool,
        warning=warning,
    )


def select_tools(all_tools: Iterable[Any], capabilities: ResolvedCapabilities) -> list[Any]:
    tool_ids = capabilities.tool_ids
    return [tool for tool in all_tools if tool.name in tool_ids]


def compose_skill_text(skill_texts: dict[str, str], capabilities: ResolvedCapabilities) -> str:
    if not capabilities.flags.skill:
        return ""

    sections: list[str] = [skill_texts.get("general", "")]
    if capabilities.diagram_tools_active:
        for key in _CAPABILITY_SKILL_KEYS:
            if getattr(capabilities.flags, key):
                sections.append(skill_texts.get(key, ""))
    if capabilities.flags.coding:
        sections.append(skill_texts.get("coding", ""))

    return "\n\n---\n\n".join(section for section in sections if section)
