"""CLI for perf-pulse: lightweight Python code profiler."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from .profiler import profile_script, load_profile, save_profile
from .analyzer import analyze_profile
from .comparator import compare_profiles
from .reporter import (
    report_terminal,
    report_json,
    report_markdown,
    report_html,
    report_comparison_terminal,
)


@click.group()
@click.version_option(package_name="perf-pulse")
def cli():
    """perf-pulse: Lightweight Python code profiler with flame graphs and hotspot detection."""
    pass


@cli.command()
@click.argument("script")
@click.option("--output", "-o", help="Save profile data to JSON file")
@click.option("--format", "-f", "fmt", default="terminal", type=click.Choice(["terminal", "json", "markdown", "html"]), help="Report format")
@click.option("--top", "-n", default=20, show_default=True, help="Number of top functions to show")
@click.option("--html-output", help="Save HTML report (with flame graph) to file")
@click.option("--args", "script_args", default="", help="Arguments to pass to the script (space-separated)")
def run(script: str, output: str | None, fmt: str, top: int, html_output: str | None, script_args: str):
    """Profile a Python script and show results.

    Examples:
        perf-pulse run myscript.py
        perf-pulse run myscript.py --output profile.json
        perf-pulse run myscript.py --format html --html-output report.html
        perf-pulse run myscript.py --args "--input data.csv --verbose"
    """
    if not Path(script).exists():
        click.secho(f"Script not found: {script}", fg="red", err=True)
        sys.exit(1)

    click.secho(f"Profiling {script}...", fg="cyan", err=True)

    args = script_args.split() if script_args else []

    try:
        result = profile_script(script, args)
    except Exception as e:
        click.secho(f"Profiling error: {e}", fg="red", err=True)
        sys.exit(1)

    click.secho(f"Done in {result.total_time:.4f}s ({result.function_count} functions)\n", fg="green", err=True)

    # Save raw profile data
    if output:
        save_profile(result, output)
        click.secho(f"Profile saved to {output}", fg="cyan", err=True)

    # Generate report
    if fmt == "terminal":
        click.echo(report_terminal(result, top))
    elif fmt == "json":
        click.echo(report_json(result))
    elif fmt == "markdown":
        click.echo(report_markdown(result, top))
    elif fmt == "html":
        html = report_html(result, top)
        if html_output:
            Path(html_output).write_text(html, encoding="utf-8")
            click.secho(f"HTML report saved to {html_output}", fg="green", err=True)
        else:
            click.echo(html)

    # Also save HTML if --html-output specified and format is not html
    if html_output and fmt != "html":
        html = report_html(result, top)
        Path(html_output).write_text(html, encoding="utf-8")
        click.secho(f"HTML report saved to {html_output}", fg="green", err=True)


@cli.command()
@click.argument("profile_path")
@click.option("--format", "-f", "fmt", default="terminal", type=click.Choice(["terminal", "json", "markdown", "html"]), help="Report format")
@click.option("--top", "-n", default=20, show_default=True, help="Number of top functions")
@click.option("--output", "-o", help="Save report to file")
def analyze(profile_path: str, fmt: str, top: int, output: str | None):
    """Analyze a saved profile JSON file.

    Examples:
        perf-pulse analyze profile.json
        perf-pulse analyze profile.json --format markdown --output report.md
    """
    if not Path(profile_path).exists():
        click.secho(f"Profile not found: {profile_path}", fg="red", err=True)
        sys.exit(1)

    result = load_profile(profile_path)

    if fmt == "terminal":
        report = report_terminal(result, top)
    elif fmt == "json":
        report = report_json(result)
    elif fmt == "markdown":
        report = report_markdown(result, top)
    elif fmt == "html":
        report = report_html(result, top)

    if output:
        Path(output).write_text(report, encoding="utf-8")
        click.secho(f"Report saved to {output}", fg="green")
    else:
        click.echo(report)


@cli.command()
@click.argument("baseline")
@click.argument("current")
@click.option("--format", "-f", "fmt", default="terminal", type=click.Choice(["terminal", "json"]), help="Report format")
@click.option("--threshold", "-t", default=10.0, help="Regression threshold percentage")
def compare(baseline: str, current: str, fmt: str, threshold: float):
    """Compare two profile JSON files to find regressions.

    Examples:
        perf-pulse compare baseline.json current.json
        perf-pulse compare before.json after.json --threshold 5
    """
    for path, label in [(baseline, "Baseline"), (current, "Current")]:
        if not Path(path).exists():
            click.secho(f"{label} profile not found: {path}", fg="red", err=True)
            sys.exit(1)

    base_result = load_profile(baseline)
    curr_result = load_profile(current)

    comparison = compare_profiles(base_result, curr_result, regression_threshold=threshold)

    if fmt == "terminal":
        click.echo(report_comparison_terminal(comparison))
    elif fmt == "json":
        click.echo(json.dumps(comparison.to_dict(), indent=2))


@cli.command()
@click.argument("profile_path")
@click.option("--output", "-o", default="flamegraph.html", help="Output HTML file")
@click.option("--width", "-w", default=1200, help="SVG width in pixels")
@click.option("--title", "-t", default="", help="Custom title")
def flamegraph(profile_path: str, output: str, width: int, title: str):
    """Generate an interactive flame graph from a profile JSON file.

    Examples:
        perf-pulse flamegraph profile.json
        perf-pulse flamegraph profile.json --output flame.html --width 1600
    """
    if not Path(profile_path).exists():
        click.secho(f"Profile not found: {profile_path}", fg="red", err=True)
        sys.exit(1)

    from .flamegraph import generate_flamegraph_html

    result = load_profile(profile_path)
    html = generate_flamegraph_html(result, width=width, title=title)

    Path(output).write_text(html, encoding="utf-8")
    click.secho(f"Flame graph saved to {output}", fg="green")


if __name__ == "__main__":
    cli()
