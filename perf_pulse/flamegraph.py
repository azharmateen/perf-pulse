"""Generate SVG flame graphs from profile data."""

from __future__ import annotations

import html
import hashlib
from typing import Any

from .profiler import ProfileResult, FunctionStats


# Color palette for flame graph
_COLORS = [
    "#e74c3c", "#e67e22", "#f1c40f", "#2ecc71", "#1abc9c",
    "#3498db", "#9b59b6", "#e91e63", "#ff5722", "#795548",
    "#607d8b", "#00bcd4", "#4caf50", "#ff9800", "#673ab7",
    "#2196f3", "#009688", "#cddc39", "#ff5252", "#448aff",
]


def _color_for_name(name: str) -> str:
    """Get a consistent color for a function name."""
    h = int(hashlib.md5(name.encode()).hexdigest()[:8], 16)
    return _COLORS[h % len(_COLORS)]


def _build_stack_tree(profile: ProfileResult) -> dict:
    """Build a tree structure from function call relationships."""
    # Build adjacency from callers
    children: dict[str, list[str]] = {}
    func_map: dict[str, FunctionStats] = {}

    for func in profile.functions:
        key = func.full_name
        func_map[key] = func
        for caller in func.callers:
            children.setdefault(caller, []).append(key)

    # Find roots (functions with no callers or the top-level caller)
    all_called = set()
    for kids in children.values():
        all_called.update(kids)

    roots = [key for key in func_map if key not in all_called]
    if not roots:
        # Use top cumtime functions as roots
        sorted_funcs = sorted(profile.functions, key=lambda f: f.cumtime, reverse=True)
        roots = [sorted_funcs[0].full_name] if sorted_funcs else []

    return {
        "children": children,
        "func_map": func_map,
        "roots": roots,
    }


def _collect_stacks(
    tree: dict,
    node: str,
    current_stack: list[str],
    stacks: list[tuple[list[str], float]],
    visited: set[str],
    max_depth: int = 30,
):
    """Collect all call stacks with their times."""
    if len(current_stack) >= max_depth or node in visited:
        return

    visited.add(node)
    current_stack.append(node)
    func = tree["func_map"].get(node)
    time_val = func.tottime if func else 0

    kids = tree["children"].get(node, [])
    if not kids or len(current_stack) >= max_depth:
        if time_val > 0:
            stacks.append((list(current_stack), time_val))
    else:
        # Add self-time for non-leaf nodes
        child_tot = sum(
            tree["func_map"][c].tottime
            for c in kids
            if c in tree["func_map"]
        )
        self_time = time_val - child_tot if time_val > child_tot else 0
        if self_time > 0:
            stacks.append((list(current_stack) + ["(self)"], self_time))

        for child in kids:
            _collect_stacks(tree, child, current_stack, stacks, set(visited), max_depth)

    current_stack.pop()


def generate_flamegraph_svg(
    profile: ProfileResult,
    width: int = 1200,
    row_height: int = 20,
    font_size: int = 12,
    title: str = "",
) -> str:
    """Generate an SVG flame graph from profile data.

    Args:
        profile: Profile result to visualize.
        width: SVG width in pixels.
        row_height: Height of each stack frame row.
        font_size: Font size for labels.
        title: Optional title for the graph.

    Returns:
        SVG string.
    """
    if not title:
        title = f"Flame Graph: {profile.script}"

    # Build flat flame data from top functions sorted by cumtime
    sorted_funcs = sorted(profile.functions, key=lambda f: f.cumtime, reverse=True)

    # Filter to meaningful functions
    min_time = profile.total_time * 0.005  # 0.5% minimum visibility
    visible = [f for f in sorted_funcs if f.cumtime >= min_time][:50]

    if not visible:
        visible = sorted_funcs[:20]

    total_time = profile.total_time or sum(f.cumtime for f in visible) or 1.0
    margin = 10
    usable_width = width - 2 * margin
    header_height = 40

    # Simple flat flame: each function gets a row proportional to its time
    # Group by depth (approximated by caller relationships)
    rows: list[list[tuple[FunctionStats, float, float]]] = []

    # Build a simple two-level flame: root functions and their direct callees
    root_funcs = [f for f in visible if not f.callers or all(_is_internal_caller(c) for c in f.callers)]
    if not root_funcs:
        root_funcs = visible[:5]

    # Row 0: full width bar (total)
    rows.append([])

    # Row 1: top-level functions split by time proportion
    x = 0.0
    level1: list[tuple[FunctionStats, float, float]] = []
    for func in root_funcs:
        w = (func.cumtime / total_time) * usable_width
        if w < 2:
            continue
        level1.append((func, x, w))
        x += w
    rows.append(level1)

    # Row 2: sub-functions (callers → callees)
    level2: list[tuple[FunctionStats, float, float]] = []
    for func in visible:
        if func in root_funcs:
            continue
        w = (func.cumtime / total_time) * usable_width
        if w < 2:
            continue
        level2.append((func, x % usable_width, w))
        x += w
    if level2:
        rows.append(level2)

    height = header_height + (len(rows) + 1) * row_height + 20

    # Build SVG
    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<style>',
        '  .frame:hover { stroke: #333; stroke-width: 1.5; opacity: 0.8; cursor: pointer; }',
        f'  text {{ font-family: monospace; font-size: {font_size}px; fill: #fff; }}',
        '  .title { font-size: 14px; fill: #333; font-weight: bold; }',
        '  .info { font-size: 11px; fill: #666; }',
        '</style>',
        f'<rect width="{width}" height="{height}" fill="#f8f8f8"/>',
        f'<text x="{margin}" y="20" class="title">{html.escape(title)}</text>',
        f'<text x="{margin}" y="35" class="info">Total: {total_time:.4f}s | '
        f'Functions: {profile.function_count}</text>',
    ]

    # Render the "all" bar at bottom
    base_y = height - 20 - row_height
    svg_parts.append(
        f'<rect class="frame" x="{margin}" y="{base_y}" '
        f'width="{usable_width}" height="{row_height - 1}" fill="#666" rx="2">'
        f'<title>all ({total_time:.4f}s)</title></rect>'
    )
    svg_parts.append(
        f'<text x="{margin + 4}" y="{base_y + row_height - 5}">all ({total_time:.4f}s)</text>'
    )

    # Render function bars
    for row_idx, row in enumerate(rows):
        y = base_y - (row_idx + 1) * row_height

        for func, x_pos, w in row:
            color = _color_for_name(func.name)
            name = func.name
            pct = (func.cumtime / total_time * 100) if total_time > 0 else 0

            # Truncate label to fit
            max_chars = int(w / (font_size * 0.6))
            label = name[:max_chars] if max_chars > 2 else ""

            tooltip = (
                f"{func.full_name}\n"
                f"cumtime: {func.cumtime:.4f}s ({pct:.1f}%)\n"
                f"tottime: {func.tottime:.4f}s\n"
                f"calls: {func.ncalls:,}"
            )

            svg_parts.append(
                f'<rect class="frame" x="{margin + x_pos:.1f}" y="{y}" '
                f'width="{w:.1f}" height="{row_height - 1}" fill="{color}" rx="2">'
                f'<title>{html.escape(tooltip)}</title></rect>'
            )
            if label:
                svg_parts.append(
                    f'<text x="{margin + x_pos + 4:.1f}" y="{y + row_height - 5}">'
                    f'{html.escape(label)}</text>'
                )

    svg_parts.append('</svg>')
    return "\n".join(svg_parts)


def generate_flamegraph_html(profile: ProfileResult, **kwargs) -> str:
    """Generate a self-contained HTML page with the flame graph."""
    svg = generate_flamegraph_svg(profile, **kwargs)
    return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Flame Graph: {html.escape(profile.script)}</title>
    <style>
        body {{ margin: 0; padding: 20px; background: #f5f5f5; font-family: sans-serif; }}
        h1 {{ font-size: 18px; color: #333; }}
        .info {{ color: #666; margin-bottom: 10px; }}
        .graph {{ background: white; padding: 10px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }}
    </style>
</head>
<body>
    <h1>perf-pulse Flame Graph</h1>
    <p class="info">Script: {html.escape(profile.script)} | Profiled: {profile.timestamp}</p>
    <div class="graph">
        {svg}
    </div>
</body>
</html>"""


def _is_internal_caller(caller: str) -> bool:
    """Check if a caller string is an internal/builtin."""
    markers = ["<frozen", "<built-in", "importlib", "/lib/python"]
    return any(m in caller for m in markers)
