"""Compare two profile results: find regressions, improvements, and new hotspots."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .profiler import ProfileResult, FunctionStats


@dataclass
class FunctionDiff:
    """Difference for a single function between two profiles."""
    name: str
    filename: str
    # Baseline values
    base_cumtime: float
    base_tottime: float
    base_ncalls: int
    # Current values
    curr_cumtime: float
    curr_tottime: float
    curr_ncalls: int
    # Changes
    cumtime_delta: float
    tottime_delta: float
    ncalls_delta: int
    cumtime_pct_change: float  # percentage change
    tottime_pct_change: float
    ncalls_pct_change: float
    # Classification
    category: str  # "regression", "improvement", "new", "removed", "unchanged"

    @property
    def is_regression(self) -> bool:
        return self.category == "regression"

    @property
    def is_improvement(self) -> bool:
        return self.category == "improvement"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "filename": self.filename,
            "category": self.category,
            "base_cumtime": round(self.base_cumtime, 6),
            "curr_cumtime": round(self.curr_cumtime, 6),
            "cumtime_delta": round(self.cumtime_delta, 6),
            "cumtime_pct_change": round(self.cumtime_pct_change, 1),
            "base_ncalls": self.base_ncalls,
            "curr_ncalls": self.curr_ncalls,
            "ncalls_pct_change": round(self.ncalls_pct_change, 1),
        }


@dataclass
class ComparisonResult:
    """Complete comparison between two profiles."""
    baseline_script: str
    current_script: str
    baseline_total: float
    current_total: float
    total_change_pct: float
    regressions: list[FunctionDiff]
    improvements: list[FunctionDiff]
    new_functions: list[FunctionDiff]
    removed_functions: list[FunctionDiff]
    all_diffs: list[FunctionDiff]

    @property
    def is_faster(self) -> bool:
        return self.current_total < self.baseline_total

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseline_script": self.baseline_script,
            "current_script": self.current_script,
            "baseline_total_time": round(self.baseline_total, 4),
            "current_total_time": round(self.current_total, 4),
            "total_change_pct": round(self.total_change_pct, 1),
            "regression_count": len(self.regressions),
            "improvement_count": len(self.improvements),
            "new_function_count": len(self.new_functions),
            "removed_function_count": len(self.removed_functions),
            "regressions": [d.to_dict() for d in self.regressions],
            "improvements": [d.to_dict() for d in self.improvements],
            "new_functions": [d.to_dict() for d in self.new_functions],
        }


def _pct_change(old: float, new: float) -> float:
    """Calculate percentage change."""
    if old == 0:
        return 100.0 if new > 0 else 0.0
    return ((new - old) / old) * 100


# Thresholds for classification
REGRESSION_THRESHOLD = 10.0  # 10% slower
IMPROVEMENT_THRESHOLD = -10.0  # 10% faster
MIN_TIME_SIGNIFICANCE = 0.001  # Ignore changes under 1ms


def compare_profiles(
    baseline: ProfileResult,
    current: ProfileResult,
    regression_threshold: float = REGRESSION_THRESHOLD,
    improvement_threshold: float = IMPROVEMENT_THRESHOLD,
) -> ComparisonResult:
    """Compare two profile results and find regressions/improvements.

    Args:
        baseline: The baseline/reference profile.
        current: The current profile to compare against baseline.
        regression_threshold: Percentage increase to classify as regression.
        improvement_threshold: Percentage decrease to classify as improvement.

    Returns:
        ComparisonResult with detailed per-function differences.
    """
    # Index functions by name
    base_map: dict[str, FunctionStats] = {}
    for f in baseline.functions:
        base_map[f.full_name] = f

    curr_map: dict[str, FunctionStats] = {}
    for f in current.functions:
        curr_map[f.full_name] = f

    all_names = set(base_map.keys()) | set(curr_map.keys())

    diffs: list[FunctionDiff] = []
    regressions: list[FunctionDiff] = []
    improvements: list[FunctionDiff] = []
    new_functions: list[FunctionDiff] = []
    removed_functions: list[FunctionDiff] = []

    for name in all_names:
        base_func = base_map.get(name)
        curr_func = curr_map.get(name)

        if base_func and curr_func:
            cum_pct = _pct_change(base_func.cumtime, curr_func.cumtime)
            tot_pct = _pct_change(base_func.tottime, curr_func.tottime)
            calls_pct = _pct_change(base_func.ncalls, curr_func.ncalls)

            # Classify
            if cum_pct >= regression_threshold and curr_func.cumtime >= MIN_TIME_SIGNIFICANCE:
                category = "regression"
            elif cum_pct <= improvement_threshold and base_func.cumtime >= MIN_TIME_SIGNIFICANCE:
                category = "improvement"
            else:
                category = "unchanged"

            diff = FunctionDiff(
                name=curr_func.name,
                filename=curr_func.filename,
                base_cumtime=base_func.cumtime,
                base_tottime=base_func.tottime,
                base_ncalls=base_func.ncalls,
                curr_cumtime=curr_func.cumtime,
                curr_tottime=curr_func.tottime,
                curr_ncalls=curr_func.ncalls,
                cumtime_delta=curr_func.cumtime - base_func.cumtime,
                tottime_delta=curr_func.tottime - base_func.tottime,
                ncalls_delta=curr_func.ncalls - base_func.ncalls,
                cumtime_pct_change=cum_pct,
                tottime_pct_change=tot_pct,
                ncalls_pct_change=calls_pct,
                category=category,
            )

        elif curr_func and not base_func:
            diff = FunctionDiff(
                name=curr_func.name,
                filename=curr_func.filename,
                base_cumtime=0, base_tottime=0, base_ncalls=0,
                curr_cumtime=curr_func.cumtime,
                curr_tottime=curr_func.tottime,
                curr_ncalls=curr_func.ncalls,
                cumtime_delta=curr_func.cumtime,
                tottime_delta=curr_func.tottime,
                ncalls_delta=curr_func.ncalls,
                cumtime_pct_change=100.0,
                tottime_pct_change=100.0,
                ncalls_pct_change=100.0,
                category="new",
            )
        else:
            # base_func exists, curr_func does not
            diff = FunctionDiff(
                name=base_func.name,
                filename=base_func.filename,
                base_cumtime=base_func.cumtime,
                base_tottime=base_func.tottime,
                base_ncalls=base_func.ncalls,
                curr_cumtime=0, curr_tottime=0, curr_ncalls=0,
                cumtime_delta=-base_func.cumtime,
                tottime_delta=-base_func.tottime,
                ncalls_delta=-base_func.ncalls,
                cumtime_pct_change=-100.0,
                tottime_pct_change=-100.0,
                ncalls_pct_change=-100.0,
                category="removed",
            )

        diffs.append(diff)

        if diff.category == "regression":
            regressions.append(diff)
        elif diff.category == "improvement":
            improvements.append(diff)
        elif diff.category == "new":
            new_functions.append(diff)
        elif diff.category == "removed":
            removed_functions.append(diff)

    # Sort regressions by absolute time increase
    regressions.sort(key=lambda d: d.cumtime_delta, reverse=True)
    improvements.sort(key=lambda d: d.cumtime_delta)
    new_functions.sort(key=lambda d: d.curr_cumtime, reverse=True)

    total_pct = _pct_change(baseline.total_time, current.total_time)

    return ComparisonResult(
        baseline_script=baseline.script,
        current_script=current.script,
        baseline_total=baseline.total_time,
        current_total=current.total_time,
        total_change_pct=total_pct,
        regressions=regressions,
        improvements=improvements,
        new_functions=new_functions,
        removed_functions=removed_functions,
        all_diffs=diffs,
    )
