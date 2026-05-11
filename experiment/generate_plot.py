"""Compare multiple enriched benchmark result files by problem and model."""

from __future__ import annotations

import argparse
import json
import pathlib
from statistics import mean
from typing import Any


PROBLEM_ORDER = [
    "ride_L1",
    "oil_L1",
    "logistics_L1",
    "logistics_L2",
]

TOOL_CONFIGS = [
    {
        "label": "(no tools)",
        "flags": {
            "skill": False,
            "nodearcs_granular": False,
            "nodearcs_batch": False,
            "params_noflat": False,
            "params_noflat_batch": False,
            "params_flat": False,
            "params_flat_batch": False,
            "coding": False,
        },
        "color": "#4E79A7",
    },
    {
        "label": "--skill --nodearcs-granular --params-noflat",
        "flags": {
            "skill": True,
            "nodearcs_granular": True,
            "nodearcs_batch": False,
            "params_noflat": True,
            "params_noflat_batch": False,
            "params_flat": False,
            "params_flat_batch": False,
            "coding": False,
        },
        "color": "#F28E2B",
    },
    {
        "label": "--skill --nodearcs-batch --params-noflat-batch",
        "flags": {
            "skill": True,
            "nodearcs_granular": False,
            "nodearcs_batch": True,
            "params_noflat": False,
            "params_noflat_batch": True,
            "params_flat": False,
            "params_flat_batch": False,
            "coding": False,
        },
        "color": "#E15759",
    },
    {
        "label": "--skill --nodearcs-batch --params-flat",
        "flags": {
            "skill": True,
            "nodearcs_granular": False,
            "nodearcs_batch": True,
            "params_noflat": False,
            "params_noflat_batch": False,
            "params_flat": True,
            "params_flat_batch": False,
            "coding": False,
        },
        "color": "#76B7B2",
    },
    {
        "label": "--skill --nodearcs-batch --params-flat-batch",
        "flags": {
            "skill": True,
            "nodearcs_granular": False,
            "nodearcs_batch": True,
            "params_noflat": False,
            "params_noflat_batch": False,
            "params_flat": False,
            "params_flat_batch": True,
            "coding": False,
        },
        "color": "#59A14F",
    },
    {
        "label": "--skill --coding",
        "flags": {
            "skill": True,
            "nodearcs_granular": False,
            "nodearcs_batch": False,
            "params_noflat": False,
            "params_noflat_batch": False,
            "params_flat": False,
            "params_flat_batch": False,
            "coding": True,
        },
        "color": "#EDC948",
    },
]

FLAG_KEYS = tuple(TOOL_CONFIGS[0]["flags"].keys())


def _load_results(path: pathlib.Path) -> list[dict[str, Any]]:
    raw_text = path.read_text(encoding="utf-8").strip()
    if not raw_text:
        return []
    if raw_text.startswith("["):
        return json.loads(raw_text)
    return [json.loads(line) for line in raw_text.splitlines() if line.strip()]


def _model_label(path: pathlib.Path) -> str:
    stem = path.stem
    for prefix in ("results_enriched_", "results_"):
        if stem.startswith(prefix):
            stem = stem[len(prefix):]
            break
    return stem.replace("_", " ")


def _config_key(flags: dict[str, Any]) -> tuple[bool, ...]:
    return tuple(bool(flags.get(key, False)) for key in FLAG_KEYS)


def _known_config_keys() -> dict[tuple[bool, ...], int]:
    return {_config_key(config["flags"]): index for index, config in enumerate(TOOL_CONFIGS)}


def _collect_metrics(records: list[dict[str, Any]]) -> dict[tuple[str, int], dict[str, list[float]]]:
    config_index_by_key = _known_config_keys()
    metrics: dict[tuple[str, int], dict[str, list[float]]] = {}

    for record in records:
        problem_id = record.get("problem_id")
        if problem_id not in PROBLEM_ORDER:
            continue

        config_index = config_index_by_key.get(_config_key(record.get("flags") or {}))
        if config_index is None:
            continue

        latency_s = record.get("latency_s")
        if latency_s is None:
            latency_s = (record.get("langfuse") or {}).get("langfuse_latency_s")
        if latency_s is None:
            continue

        entry = metrics.setdefault((problem_id, config_index), {"latency_s": [], "score": [], "n_tool_calls": []})
        entry["latency_s"].append(float(latency_s))
        score = record.get("score")
        if score is not None:
            entry["score"].append(float(score))
        n_tool_calls = record.get("n_tool_calls")
        if n_tool_calls is not None:
            entry["n_tool_calls"].append(float(n_tool_calls))

    return metrics


def _metric_label(samples: dict[str, list[float]]) -> str:
    latency_samples = samples["latency_s"]
    latency = mean(latency_samples)
    score_samples = samples.get("score", [])
    tool_call_samples = samples.get("n_tool_calls", [])
    score_label = f"score {mean(score_samples):.2f}" if score_samples else "score n/a"
    tools_label = f"tools {mean(tool_call_samples):.1f}" if tool_call_samples else "tools n/a"

    if len(latency_samples) == 1:
        return f"{latency:.1f}s | {score_label} | {tools_label}"
    return f"{latency:.1f}s avg | {score_label} avg | {tools_label} avg (n={len(latency_samples)})"


def plot_model_problem_clusters(
    input_paths: list[str | pathlib.Path],
    output_path: str | pathlib.Path,
    title: str = "Benchmark latency by problem, model, and tool configuration",
) -> list[pathlib.Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.patches as mpatches
    import matplotlib.pyplot as plt

    paths = [pathlib.Path(path) for path in input_paths]
    output_path = pathlib.Path(output_path)
    model_metrics = [(_model_label(path), _collect_metrics(_load_results(path))) for path in paths]

    n_models = len(model_metrics)
    n_configs = len(TOOL_CONFIGS)
    bar_height = 0.12
    model_gap = 0.18
    model_height = n_configs * bar_height + model_gap

    written: list[pathlib.Path] = []

    for problem_id in PROBLEM_ORDER:
        fig_height = max(4.5, n_models * 1.05 + 2.0)
        fig, ax = plt.subplots(figsize=(17, fig_height))

        max_latency = 0.0
        model_ticks: list[float] = []
        model_ticklabels: list[str] = []

        for model_index, (model_label, metrics) in enumerate(model_metrics):
            model_bottom = (n_models - model_index - 1) * model_height
            model_center = model_bottom + ((n_configs - 1) * bar_height) / 2
            model_ticks.append(model_center)
            model_ticklabels.append(model_label)

            for config_index, config in enumerate(TOOL_CONFIGS):
                y = model_bottom + (n_configs - config_index - 1) * bar_height
                samples = metrics.get((problem_id, config_index), {})
                latency_samples = samples.get("latency_s", [])
                if not latency_samples:
                    ax.text(
                        0.2,
                        y,
                        "missing",
                        va="center",
                        ha="left",
                        fontsize=6,
                        color="#777777",
                        style="italic",
                    )
                    continue

                value = mean(latency_samples)
                max_latency = max(max_latency, value)
                ax.barh(
                    y,
                    value,
                    height=bar_height * 0.82,
                    color=config["color"],
                    edgecolor="white",
                    linewidth=0.6,
                    zorder=3,
                )
                ax.text(
                    value + max(max_latency * 0.01, 0.15),
                    y,
                    _metric_label(samples),
                    va="center",
                    ha="left",
                    fontsize=6,
                    color="#333333",
                )

        x_padding = max(max_latency * 0.28, 1.0)
        ax.set_xlim(0, max_latency + x_padding)
        ax.set_yticks(model_ticks)
        ax.set_yticklabels(model_ticklabels, fontsize=8)
        ax.set_xlabel("Latency (seconds)", fontsize=10)
        ax.set_title(f"{title} - {problem_id}", fontsize=12, fontweight="bold", pad=14)
        ax.grid(axis="x", linestyle="--", linewidth=0.5, alpha=0.35, zorder=1)

        for spine in ["top", "right", "left"]:
            ax.spines[spine].set_visible(False)

        handles = [
            mpatches.Patch(color=config["color"], label=config["label"])
            for config in TOOL_CONFIGS
        ]
        ax.legend(
            handles=handles,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.18),
            ncol=2,
            fontsize=8,
            framealpha=0.95,
        )

        fig.tight_layout()
        fig.subplots_adjust(bottom=0.28, left=0.14)
        problem_output_path = _output_path_for_problem(output_path, problem_id)
        problem_output_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(problem_output_path, dpi=150, bbox_inches="tight")
        plt.close(fig)

        print(f"Saved plot: {problem_output_path}")
        written.append(problem_output_path)

    return written


def _output_path_for_problem(output_path: pathlib.Path, problem_id: str) -> pathlib.Path:
    if output_path.suffix:
        return output_path.parent / f"{output_path.stem}_{problem_id}{output_path.suffix}"
    return output_path / f"plot_{problem_id}.png"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Plot clustered horizontal bars for multiple enriched benchmark result files."
    )
    parser.add_argument("inputs", nargs="+", help="Paths to enriched results JSON/JSONL files, one per model")
    parser.add_argument(
        "--output",
        default=str(pathlib.Path(__file__).parent / "generated_plots"),
        help=(
            "Output directory or image base path. If it ends in .png, writes one file per problem "
            "using that stem (default: experiment/generated_plots/)"
        ),
    )
    parser.add_argument(
        "--title",
        default="Benchmark latency by problem, model, and tool configuration",
        help="Plot title",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    plot_model_problem_clusters(args.inputs, args.output, args.title)


if __name__ == "__main__":
    main()
