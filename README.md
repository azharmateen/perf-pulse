# perf-pulse

[![Built with Claude Code](https://img.shields.io/badge/Built%20with-Claude%20Code-blue?logo=anthropic&logoColor=white)](https://claude.ai/code)


**Lightweight Python code profiler with flame graphs and hotspot detection.**

Profile any Python script, find the slow parts, generate flame graphs, compare before/after. One dependency (Rich for terminal output), zero config.

## Why perf-pulse?

- **One-command profiling** -- `perf-pulse run script.py` and you get a full breakdown
- **SVG flame graphs** -- self-contained HTML flame graphs you can open in any browser
- **Hotspot detection** -- automatically finds functions consuming disproportionate time
- **N+1 detection** -- flags functions called thousands of times (common ORM/query pattern)
- **Profile comparison** -- compare two runs to find regressions and improvements with percentage changes
- **Multiple report formats** -- terminal table, JSON, Markdown, HTML with embedded flame graph

## Install

```bash
pip install perf-pulse
```

## Quick Start

```bash
# Profile a script
perf-pulse run myscript.py

# Save profile data for later analysis
perf-pulse run myscript.py --output profile.json

# Generate HTML report with flame graph
perf-pulse run myscript.py --format html --html-output report.html

# Analyze a saved profile
perf-pulse analyze profile.json

# Compare two profiles (find regressions)
perf-pulse compare baseline.json current.json

# Generate standalone flame graph
perf-pulse flamegraph profile.json --output flame.html
```

## Example Output

```
perf-pulse Profile Report
Script: examples/slow_sort.py
Total time: 2.3471s | Functions: 847

Top 20 Hotspots (by cumulative time)
 #  Function              Cum. Time  Self Time  Calls   Per Call   % Total
 1  bubble_sort           1.8234s    1.8230s    1       1823.4ms   77.7%
 2  process_data          0.4102s    0.0012s    1       410.2ms    17.5%
 3  read_file             0.0891s    0.0003s    50      1.78ms     3.8%
 ...

Possible N+1 Patterns (1):
  validate_row called 10,000 times
```

## Profile Comparison

```bash
perf-pulse compare before.json after.json

# Profile Comparison
# Baseline: script.py (2.3471s)
# Current:  script.py (0.8923s)
# Overall: 62.0% faster
#
# Regressions (1)
# Function        Baseline    Current     Change
# json_parse      0.0012s     0.0089s     +641.7%
#
# Improvements (3)
# Function        Baseline    Current     Change
# bubble_sort     1.8234s     0.3201s     -82.4%
# process_data    0.4102s     0.2891s     -29.5%
```

## Commands

| Command | Description |
|---------|-------------|
| `perf-pulse run script.py` | Profile a script and show results |
| `perf-pulse analyze profile.json` | Analyze a saved profile |
| `perf-pulse compare base.json curr.json` | Compare two profiles |
| `perf-pulse flamegraph profile.json` | Generate flame graph HTML |

### Options

| Flag | Description |
|------|-------------|
| `--output`, `-o` | Save profile data as JSON |
| `--format`, `-f` | Report format: terminal, json, markdown, html |
| `--top`, `-n` | Number of top functions to show (default: 20) |
| `--html-output` | Save HTML report with flame graph |
| `--threshold`, `-t` | Regression threshold percentage (default: 10%) |

## Python API

```python
from perf_pulse.profiler import profile_script, save_profile
from perf_pulse.analyzer import analyze_profile
from perf_pulse.comparator import compare_profiles
from perf_pulse.flamegraph import generate_flamegraph_html

# Profile
result = profile_script("myscript.py")
save_profile(result, "profile.json")

# Analyze
analysis = analyze_profile(result)
for hotspot in analysis.hotspots:
    print(f"{hotspot.function.name}: {hotspot.description}")

# Compare
baseline = load_profile("before.json")
current = load_profile("after.json")
comparison = compare_profiles(baseline, current)
print(f"Overall: {comparison.total_change_pct:.1f}% change")
for reg in comparison.regressions:
    print(f"  REGRESSION: {reg.name} +{reg.cumtime_pct_change:.1f}%")

# Flame graph
html = generate_flamegraph_html(result)
open("flame.html", "w").write(html)
```

## License

MIT
