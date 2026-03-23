"""Profile runner: wrap cProfile to collect function-level timing data."""

from __future__ import annotations

import cProfile
import json
import os
import pstats
import sys
import tempfile
import time
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path
from typing import Any


@dataclass
class FunctionStats:
    """Statistics for a single function."""
    name: str
    filename: str
    lineno: int
    ncalls: int
    tottime: float  # Total time in this function (excluding sub-calls)
    cumtime: float  # Cumulative time (including sub-calls)
    percall_tot: float  # tottime / ncalls
    percall_cum: float  # cumtime / ncalls
    callers: list[str] = field(default_factory=list)

    @property
    def full_name(self) -> str:
        return f"{self.filename}:{self.lineno}({self.name})"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "filename": self.filename,
            "lineno": self.lineno,
            "ncalls": self.ncalls,
            "tottime": round(self.tottime, 6),
            "cumtime": round(self.cumtime, 6),
            "percall_tot": round(self.percall_tot, 6),
            "percall_cum": round(self.percall_cum, 6),
            "callers": self.callers,
        }


@dataclass
class ProfileResult:
    """Complete profile result."""
    script: str
    total_time: float
    function_count: int
    functions: list[FunctionStats]
    timestamp: str = ""
    python_version: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.strftime("%Y-%m-%dT%H:%M:%S")
        if not self.python_version:
            self.python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "script": self.script,
            "total_time": round(self.total_time, 6),
            "function_count": self.function_count,
            "timestamp": self.timestamp,
            "python_version": self.python_version,
            "functions": [f.to_dict() for f in self.functions],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_json(cls, data: str | dict) -> "ProfileResult":
        if isinstance(data, str):
            data = json.loads(data)

        functions = []
        for f in data.get("functions", []):
            functions.append(FunctionStats(
                name=f["name"],
                filename=f["filename"],
                lineno=f["lineno"],
                ncalls=f["ncalls"],
                tottime=f["tottime"],
                cumtime=f["cumtime"],
                percall_tot=f["percall_tot"],
                percall_cum=f["percall_cum"],
                callers=f.get("callers", []),
            ))

        return cls(
            script=data["script"],
            total_time=data["total_time"],
            function_count=data["function_count"],
            functions=functions,
            timestamp=data.get("timestamp", ""),
            python_version=data.get("python_version", ""),
        )

    def get_top_by_cumtime(self, n: int = 20) -> list[FunctionStats]:
        return sorted(self.functions, key=lambda f: f.cumtime, reverse=True)[:n]

    def get_top_by_tottime(self, n: int = 20) -> list[FunctionStats]:
        return sorted(self.functions, key=lambda f: f.tottime, reverse=True)[:n]

    def get_top_by_calls(self, n: int = 20) -> list[FunctionStats]:
        return sorted(self.functions, key=lambda f: f.ncalls, reverse=True)[:n]


def _parse_pstats(stats: pstats.Stats) -> list[FunctionStats]:
    """Parse pstats.Stats into a list of FunctionStats."""
    functions: list[FunctionStats] = []

    for (filename, lineno, name), (cc, nc, tt, ct, callers_dict) in stats.stats.items():
        caller_names = []
        for (cf, cl, cn) in callers_dict:
            caller_names.append(f"{cf}:{cl}({cn})")

        functions.append(FunctionStats(
            name=name,
            filename=filename,
            lineno=lineno,
            ncalls=nc,
            tottime=tt,
            cumtime=ct,
            percall_tot=tt / nc if nc > 0 else 0,
            percall_cum=ct / nc if nc > 0 else 0,
            callers=caller_names,
        ))

    return functions


def profile_script(script_path: str, args: list[str] | None = None) -> ProfileResult:
    """Profile a Python script using cProfile.

    Args:
        script_path: Path to the Python script to profile.
        args: Optional command-line arguments for the script.

    Returns:
        ProfileResult with all function-level statistics.
    """
    script = Path(script_path).resolve()
    if not script.exists():
        raise FileNotFoundError(f"Script not found: {script_path}")

    # Save/restore sys.argv for the script
    old_argv = sys.argv[:]
    sys.argv = [str(script)] + (args or [])

    # Add script directory to path
    script_dir = str(script.parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    profiler = cProfile.Profile()

    start = time.monotonic()
    try:
        code = compile(script.read_text(encoding="utf-8"), str(script), "exec")
        profiler.enable()
        exec(code, {"__name__": "__main__", "__file__": str(script)})
        profiler.disable()
    except SystemExit:
        profiler.disable()
    except Exception as e:
        profiler.disable()
        raise RuntimeError(f"Script error: {e}") from e
    finally:
        sys.argv = old_argv
        elapsed = time.monotonic() - start

    # Parse results
    stats = pstats.Stats(profiler)
    functions = _parse_pstats(stats)

    return ProfileResult(
        script=str(script),
        total_time=elapsed,
        function_count=len(functions),
        functions=functions,
    )


def load_profile(path: str) -> ProfileResult:
    """Load a profile result from a JSON file."""
    content = Path(path).read_text(encoding="utf-8")
    return ProfileResult.from_json(content)


def save_profile(result: ProfileResult, path: str):
    """Save a profile result to a JSON file."""
    Path(path).write_text(result.to_json(), encoding="utf-8")
