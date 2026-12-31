# ReDexter contributor guide

Use [the pilot plan](benchmarks/NEXT.md) for new evaluation work. The original River Ferry workflow checks redexter/ against `51e03d5` and benchmarks/fare/ against `7e75464`. Preserve those historical runs. For a changed compiler or fixture, create a separately identified comparison. Keep raw benchmark artifacts private and link only reviewed evidence summaries.

Read PROJECT.md for the product goal, PROGRESS.md for the latest evidence and TASKS.md for the next acceptance check. Inspect the working tree before editing. Keep the existing Java pipeline working independently.

Use owned or authorized fixtures. Run lightweight Python checks locally. Keep Android builds, Java compilation, device runs and model workloads off the owner's laptop. Keep private inputs, generated workspaces, signing material and credentials out of Git.

```sh
python3 -m redexter.rsmali demo
python3 -m pytest -q tests/rsmali tests/test_fare_benchmark.py
python3 -m pytest -q -k 'not multi_tool_agent_reads and not correct_repair and not compile_clean_change and not stage_3b'
```

Use an environment with the project's development dependencies for pytest. The demo needs only Python. For each supported edit test exact untouched bytes, actual changed bytes, boundary values and rejected alternatives. Keep unknown code intact. Report separately what was parsed, exported, assembled and observed on a device. Update the checkpoint and handoff when finishing a milestone.
