# Scored run trace manifest

The submitted full-dataset run is a deterministic local Python run, not an LLM agent/API session. The run is reproducible with `py code/main.py`. Per-case retrieved evidence IDs and decisions are recorded in `output.csv`; per-case deterministic evaluation verdicts are in `evaluation/evaluation.md`. There are no external model calls or hidden model traces to export.
