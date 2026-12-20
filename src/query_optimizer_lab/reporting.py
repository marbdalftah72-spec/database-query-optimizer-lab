"""Render analysis results as text, Markdown, or JSON."""
from __future__ import annotations

import json


def analysis_to_text(analysis):
    lines = [
        "Query Analysis",
        "=" * 60,
        f"SQL: {analysis['sql']}",
        f"Fingerprint: {analysis['fingerprint']}",
        f"Valid: {analysis['validation']['valid']}",
    ]
    for warning in analysis["validation"]["warnings"]:
        lines.append(f"  warning: {warning}")
    for error in analysis["validation"]["errors"]:
        lines.append(f"  error: {error}")
    lines += ["", "Plan:", analysis["plan_explain"], ""]
    lines.append(f"Total cost: {analysis['total_cost']:.2f}")
    comparison = analysis.get("comparison") or {}
    if comparison:
        lines.append(
            f"Baseline cost: {comparison['baseline_cost']:.2f} "
            f"(saving {comparison['saving_percent']}%)"
        )
    if analysis.get("rewrite", {}).get("notes"):
        lines += ["", "Rewrite notes:"]
        lines += [f"  - {n}" for n in analysis["rewrite"]["notes"]]
        lines.append(f"Rewritten SQL: {analysis['rewrite']['sql']}")
    if analysis.get("recommendations"):
        lines += ["", "Recommendations:"]
        for rec in analysis["recommendations"]:
            lines.append(f"  - {rec['ddl']}  -- {rec['reason']}")
    return "\n".join(lines)


def analysis_to_markdown(analysis):
    lines = [
        "# Query Analysis",
        "",
        "```sql",
        analysis["sql"],
        "```",
        "",
        f"- Fingerprint: `{analysis['fingerprint']}`",
        f"- Valid: **{analysis['validation']['valid']}**",
        f"- Total cost: **{analysis['total_cost']:.2f}**",
        "",
        "## Plan",
        "",
        "```text",
        analysis["plan_explain"],
        "```",
    ]
    if analysis["validation"]["warnings"]:
        lines += ["", "## Warnings", ""]
        lines += [f"- {w}" for w in analysis["validation"]["warnings"]]
    if analysis.get("recommendations"):
        lines += ["", "## Recommendations", ""]
        for rec in analysis["recommendations"]:
            lines.append(f"- `{rec['ddl']}` — {rec['reason']}")
    if analysis.get("rewrite", {}).get("notes"):
        lines += ["", "## Rewrite notes", ""]
        lines += [f"- {n}" for n in analysis["rewrite"]["notes"]]
    return "\n".join(lines) + "\n"


def workload_to_markdown(summary, recommendations):
    lines = [
        "# Workload Report",
        "",
        f"- Queries: {summary['queries']}",
        f"- Executions: {summary['executions']}",
        f"- Distinct fingerprints: {summary['distinct_fingerprints']}",
        "",
        "## Hot tables",
        "",
    ]
    lines += [f"- {name}: {count}" for name, count in summary["hot_tables"]]
    lines += ["", "## Index recommendations", ""]
    if recommendations:
        for rec in recommendations:
            lines.append(
                f"- `{rec['ddl']}` — benefit {rec['estimated_benefit']}: {rec['reason']}"
            )
    else:
        lines.append("- None")
    return "\n".join(lines) + "\n"


def to_json(data):
    return json.dumps(data, indent=2, sort_keys=True, default=str)
