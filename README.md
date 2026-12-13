# Campaign allocator solution

## Run

Place the supplied `dataset/` folder beside `code/`, install Python 3.10+ and pandas, then run:

```powershell
py -m pip install -r requirements.txt
py code/main.py
py code/evaluation/main.py
```

The agent is deterministic and runs locally. It joins request scopes to delivery, exact qualifying outcome, secondary-metric, and active limit records. It applies `as_of` to delivery and report availability, requires eligible scopes and a passing settled secondary metric before funding, ranks supported placements against the requested objective, and leaves unsupported budget unallocated. It records report IDs and scope evidence in `evidence_refs_json`.

Completed A/B records available by the cutoff are included as analyzed comparisons. No causal creative edits are asserted without a grounded comparison; creative recommendations remain empty where the data-driven allocator cannot support a specific change.

## Reproducibility and limitations

The full run uses local Python only; there are no LLM/API calls, tokens, API credentials, or model costs. The implementation is conservative: it does not allocate where exact outcome or settled secondary evidence is missing. The evaluation script checks row coverage, JSON validity, budget reconciliation, eligibility, and scope caps. It is a deterministic structural/safety evaluator, not a substitute for expert semantic review of all 500 plans. Review the per-case verdicts in `code/evaluation/evaluation.md`.
