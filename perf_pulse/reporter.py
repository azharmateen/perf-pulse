"""Generate reports: terminal table, JSON, HTML, and markdown summary."""

from __future__ import annotations

import html as html_mod
import json
from typing import Any

from .profiler import ProfileResult
from .analyzer import AnalysisResult, analyze_profile
from .comparator import ComparisonResult


def report_terminal(profile: ProfileResult, top_n: int = 20) -> str:
    """Generate a rich terminal table of top hotspots."""
    from rich.console import Console
    from rich.table import Table
    from io import StringIO

    output = StringIO()
    console = Console(file=output, force_terminal=True, width=120)

    console.print(f"\n[bold cyan]perf-pulse Profile Report[/bold cyan]")
    console.print(f"[dim]Script: {profile.script}[/dim]")
    console.print(f"[dim]Total time: {profile.total_time:.4f}s | Functions: {profile.function_count}[/dim]\n")

    # Top by cumulative time
    table = Table(title=f"Top {top_n} Hotspots (by cumulative time)")
    table.add_column("#", style="dim", width=3)
    table.add_column("Function", style="bold")
    table.add_column("Cum. Time", justify="right")
    table.add_column("Self Time", justify="right")
    table.add_column("Calls", justify="right")
    table.add_column("Per Call", justify="right")
    table.add_column("% Total", justify="right")

    top = profile.get_top_by_cumtime(top_n)
    for i, func in enumerate(top, 1):
        pct = (func.cumtime / profile.total_time * 100) if profile.total_time > 0 else 0
        pct_style = "red bold" if pct > 20 else "yellow" if pct > 5 else "green"

        name = func.name
        if len(func.filename) < 30:
            name = f"{func.filename}:{func.lineno} {func.name}"

        table.add_row(
            str(i),
            name,
            f"{func.cumtime:.4f}s",
            f"{func.tottime:.4f}s",
            f"{func.ncalls:,}",
            f"{func.percall_cum * 1000:.2f}ms",
            f"[{pct_style}]{pct:.1f}%[/{pct_style}]",
        )

    console.print(table)

    # Analysis
    analysis = analyze_profile(profile, top_n=10)
    if analysis.n_plus_one:
        console.print(f"\n[yellow bold]Possible N+1 Patterns ({len(analysis.n_plus_one)}):[/yellow bold]")
        for func in analysis.n_plus_one[:5]:
            console.print(f"  [yellow]{func.name}[/yellow] called {func.ncalls:,} times")

    return output.getvalue()


def report_json(profile: ProfileResult) -> str:
    """Generate a JSON report."""
    analysis = analyze_profile(profile)
    data = {
        "profile": profile.to_dict(),
        "analysis": analysis.to_dict(),
    }
    return json.dumps(data, indent=2)


def report_markdown(profile: ProfileResult, top_n: int = 20) -> str:
    """Generate a Markdown summary report."""
    analysis = analyze_profile(profile, top_n=top_n)

    lines = [
        f"# Profile Report: {profile.script}",
        "",
        f"- **Total Time:** {profile.total_time:.4f}s",
        f"- **Functions:** {profile.function_count}",
        f"- **Timestamp:** {profile.timestamp}",
        f"- **Python:** {profile.python_version}",
        "",
        "## Top Hotspots",
        "",
        "| # | Function | Cum. Time | Self Time | Calls | % Total |",
        "|---|----------|-----------|-----------|-------|---------|",
    ]

    top = profile.get_top_by_cumtime(top_n)
    for i, func in enumerate(top, 1):
        pct = (func.cumtime / profile.total_time * 100) if profile.total_time > 0 else 0
        lines.append(
            f"| {i} | `{func.name}` | {func.cumtime:.4f}s | "
            f"{func.tottime:.4f}s | {func.ncalls:,} | {pct:.1f}% |"
        )

    if analysis.hotspots:
        lines.extend(["", "## Analysis", ""])
        for h in analysis.hotspots[:10]:
            icon = {"high": "!!!", "medium": "!!", "low": "!"}.get(h.severity, "")
            lines.append(f"- **{icon} {h.function.name}** ({h.category}): {h.description}")
            if h.suggestion:
                lines.append(f"  - Suggestion: {h.suggestion}")

    if analysis.n_plus_one:
        lines.extend(["", "## Possible N+1 Patterns", ""])
        for func in analysis.n_plus_one[:5]:
            lines.append(f"- `{func.name}` called **{func.ncalls:,}** times ({func.tottime:.4f}s total)")

    return "\n".join(lines)


def report_html(profile: ProfileResult, top_n: int = 20) -> str:
    """Generate an HTML report with embedded flame graph."""
    from .flamegraph import generate_flamegraph_svg

    svg = generate_flamegraph_svg(profile)
    analysis = analyze_profile(profile, top_n=top_n)
    top = profile.get_top_by_cumtime(top_n)

    rows_html = ""
    for i, func in enumerate(top, 1):
        pct = (func.cumtime / profile.total_time * 100) if profile.total_time > 0 else 0
        pct_color = "#e74c3c" if pct > 20 else "#f39c12" if pct > 5 else "#27ae60"
        rows_html += f"""
        <tr>
            <td>{i}</td>
            <td><code>{html_mod.escape(func.name)}</code></td>
            <td>{func.cumtime:.4f}s</td>
            <td>{func.tottime:.4f}s</td>
            <td>{func.ncalls:,}</td>
            <td style="color:{pct_color};font-weight:bold">{pct:.1f}%</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>perf-pulse Report: {html_mod.escape(profile.script)}</title>
    <style>
        body {{ font-family: -apple-system, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; background: #f5f5f5; }}
        h1 {{ color: #2c3e50; }}
        .meta {{ color: #7f8c8d; margin-bottom: 20px; }}
        .card {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); margin-bottom: 20px; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th {{ background: #34495e; color: white; padding: 10px; text-align: left; }}
        td {{ padding: 8px 10px; border-bottom: 1px solid #eee; }}
        tr:hover {{ background: #f0f0f0; }}
        code {{ background: #f0f0f0; padding: 2px 6px; border-radius: 3px; font-size: 13px; }}
        .hotspot {{ padding: 8px; margin: 4px 0; border-left: 4px solid; border-radius: 4px; }}
        .high {{ border-color: #e74c3c; background: #fdf0f0; }}
        .medium {{ border-color: #f39c12; background: #fef9f0; }}
        .low {{ border-color: #27ae60; background: #f0fdf4; }}
    </style>
</head>
<body>
    <h1>perf-pulse Profile Report</h1>
    <p class="meta">
        Script: {html_mod.escape(profile.script)} |
        Total: {profile.total_time:.4f}s |
        Functions: {profile.function_count} |
        {profile.timestamp}
    </p>

    <div class="card">
        <h2>Flame Graph</h2>
        {svg}
    </div>

    <div class="card">
        <h2>Top {top_n} Hotspots</h2>
        <table>
            <thead>
                <tr><th>#</th><th>Function</th><th>Cum. Time</th><th>Self Time</th><th>Calls</th><th>% Total</th></tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>
    </div>

    <div class="card">
        <h2>Analysis ({len(analysis.hotspots)} findings)</h2>
        {"".join(
            f'<div class="hotspot {h.severity}">'
            f'<strong>{html_mod.escape(h.function.name)}</strong> ({h.category}): {html_mod.escape(h.description)}'
            + (f'<br><em>{html_mod.escape(h.suggestion)}</em>' if h.suggestion else '')
            + '</div>'
            for h in analysis.hotspots[:15]
        )}
    </div>
</body>
</html>"""


def report_comparison_terminal(comparison: ComparisonResult) -> str:
    """Generate a terminal report for profile comparison."""
    from rich.console import Console
    from rich.table import Table
    from io import StringIO

    output = StringIO()
    console = Console(file=output, force_terminal=True, width=120)

    direction = "faster" if comparison.is_faster else "slower"
    color = "green" if comparison.is_faster else "red"

    console.print(f"\n[bold cyan]Profile Comparison[/bold cyan]")
    console.print(f"[dim]Baseline: {comparison.baseline_script} ({comparison.baseline_total:.4f}s)[/dim]")
    console.print(f"[dim]Current:  {comparison.current_script} ({comparison.current_total:.4f}s)[/dim]")
    console.print(f"[{color} bold]Overall: {abs(comparison.total_change_pct):.1f}% {direction}[/{color} bold]\n")

    if comparison.regressions:
        table = Table(title=f"Regressions ({len(comparison.regressions)})")
        table.add_column("Function", style="bold")
        table.add_column("Baseline", justify="right")
        table.add_column("Current", justify="right")
        table.add_column("Change", justify="right")

        for diff in comparison.regressions[:15]:
            table.add_row(
                diff.name,
                f"{diff.base_cumtime:.4f}s",
                f"{diff.curr_cumtime:.4f}s",
                f"[red]+{diff.cumtime_pct_change:.1f}%[/red]",
            )
        console.print(table)

    if comparison.improvements:
        table = Table(title=f"Improvements ({len(comparison.improvements)})")
        table.add_column("Function", style="bold")
        table.add_column("Baseline", justify="right")
        table.add_column("Current", justify="right")
        table.add_column("Change", justify="right")

        for diff in comparison.improvements[:15]:
            table.add_row(
                diff.name,
                f"{diff.base_cumtime:.4f}s",
                f"{diff.curr_cumtime:.4f}s",
                f"[green]{diff.cumtime_pct_change:.1f}%[/green]",
            )
        console.print(table)

    return output.getvalue()
