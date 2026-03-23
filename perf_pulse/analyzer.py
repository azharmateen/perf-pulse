"""Analyze profile data: find hotspots, expensive calls, and N+1 patterns."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .profiler import ProfileResult, FunctionStats


@dataclass
class Hotspot:
    """A detected performance hotspot."""
    function: FunctionStats
    category: str  # "time", "calls", "percall"
    severity: str  # "high", "medium", "low"
    description: str
    suggestion: str = ""


@dataclass
class AnalysisResult:
    """Complete analysis result."""
    hotspots: list[Hotspot]
    summary: dict[str, Any]
    n_plus_one: list[FunctionStats]
    expensive_calls: list[FunctionStats]

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "hotspot_count": len(self.hotspots),
            "n_plus_one_count": len(self.n_plus_one),
            "expensive_call_count": len(self.expensive_calls),
            "hotspots": [
                {
                    "function": h.function.full_name,
                    "category": h.category,
                    "severity": h.severity,
                    "description": h.description,
                    "suggestion": h.suggestion,
                }
                for h in self.hotspots
            ],
        }


# Thresholds for hotspot detection
TIME_THRESHOLD_HIGH = 0.1      # 10% of total time
TIME_THRESHOLD_MEDIUM = 0.05   # 5% of total time
CALLS_THRESHOLD = 1000         # High call count
PERCALL_THRESHOLD = 0.001      # 1ms per call is slow


def analyze_profile(
    profile: ProfileResult,
    top_n: int = 20,
    call_threshold: int = CALLS_THRESHOLD,
) -> AnalysisResult:
    """Analyze a profile result for performance issues.

    Args:
        profile: Profile result to analyze.
        top_n: Number of top hotspots to report.
        call_threshold: Call count threshold for N+1 detection.

    Returns:
        AnalysisResult with hotspots, patterns, and suggestions.
    """
    hotspots: list[Hotspot] = []
    n_plus_one: list[FunctionStats] = []
    expensive_calls: list[FunctionStats] = []

    total_time = profile.total_time
    if total_time <= 0:
        total_time = sum(f.tottime for f in profile.functions) or 1.0

    # Filter out internal/builtin functions
    user_functions = [
        f for f in profile.functions
        if not _is_internal(f)
    ]

    # Find time-based hotspots
    sorted_by_cumtime = sorted(user_functions, key=lambda f: f.cumtime, reverse=True)
    for func in sorted_by_cumtime[:top_n]:
        pct = func.cumtime / total_time if total_time > 0 else 0
        if pct >= TIME_THRESHOLD_HIGH:
            severity = "high"
        elif pct >= TIME_THRESHOLD_MEDIUM:
            severity = "medium"
        else:
            severity = "low"

        hotspots.append(Hotspot(
            function=func,
            category="time",
            severity=severity,
            description=f"Consumes {pct:.1%} of total time ({func.cumtime:.4f}s, {func.ncalls} calls)",
            suggestion=_suggest_optimization(func, pct),
        ))

    # Find N+1 query patterns (functions called excessively)
    for func in user_functions:
        if func.ncalls >= call_threshold and func.tottime > 0.001:
            n_plus_one.append(func)
            hotspots.append(Hotspot(
                function=func,
                category="calls",
                severity="high" if func.ncalls >= call_threshold * 10 else "medium",
                description=f"Called {func.ncalls:,} times (possible N+1 pattern)",
                suggestion="Consider batching, caching, or reducing the number of calls.",
            ))

    # Find expensive per-call functions
    for func in user_functions:
        if func.percall_cum >= PERCALL_THRESHOLD and func.ncalls >= 5:
            expensive_calls.append(func)
            if not any(h.function.full_name == func.full_name for h in hotspots):
                hotspots.append(Hotspot(
                    function=func,
                    category="percall",
                    severity="medium",
                    description=f"Slow per-call: {func.percall_cum * 1000:.2f}ms avg over {func.ncalls} calls",
                    suggestion="Profile this function individually to find internal bottlenecks.",
                ))

    # Sort hotspots by severity then cumtime
    severity_order = {"high": 0, "medium": 1, "low": 2}
    hotspots.sort(key=lambda h: (severity_order.get(h.severity, 3), -h.function.cumtime))

    # Build summary
    summary = {
        "total_time": round(total_time, 4),
        "function_count": len(profile.functions),
        "user_function_count": len(user_functions),
        "hotspot_count": len(hotspots),
        "n_plus_one_suspects": len(n_plus_one),
        "expensive_functions": len(expensive_calls),
        "top_function": sorted_by_cumtime[0].full_name if sorted_by_cumtime else "",
        "top_function_pct": round(
            (sorted_by_cumtime[0].cumtime / total_time * 100) if sorted_by_cumtime and total_time > 0 else 0, 1
        ),
    }

    return AnalysisResult(
        hotspots=hotspots[:top_n],
        summary=summary,
        n_plus_one=n_plus_one,
        expensive_calls=expensive_calls,
    )


def _is_internal(func: FunctionStats) -> bool:
    """Check if a function is an internal/builtin that should be filtered."""
    internal_markers = [
        "<frozen ",
        "<built-in ",
        "importlib",
        "/lib/python",
        "site-packages/",
        "{built-in method",
        "{method ",
    ]
    full = func.full_name
    return any(marker in full for marker in internal_markers)


def _suggest_optimization(func: FunctionStats, pct: float) -> str:
    """Generate optimization suggestions based on function characteristics."""
    suggestions = []

    if func.ncalls > 100 and pct > 0.1:
        suggestions.append("High call count with significant time -- consider memoization or caching.")
    if func.percall_cum > 0.01:
        suggestions.append(f"Each call takes {func.percall_cum * 1000:.1f}ms -- look for I/O or heavy computation inside.")
    if func.tottime > func.cumtime * 0.7:
        suggestions.append("Most time is spent in this function itself (not sub-calls) -- optimize the algorithm.")
    else:
        suggestions.append("Most time is in sub-calls -- profile the called functions.")

    if "sort" in func.name.lower():
        suggestions.append("Sorting detected -- check if a more efficient sort or data structure is possible.")
    if "read" in func.name.lower() or "write" in func.name.lower() or "open" in func.name.lower():
        suggestions.append("I/O operation -- consider buffering, async I/O, or reducing file operations.")

    return " ".join(suggestions) if suggestions else "Review this function for optimization opportunities."
