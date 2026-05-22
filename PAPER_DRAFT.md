# WEDNESDAY: Resilient Mutation Pipelines with Local Fallback, Behavioral Regression, and Structured Metrics

## Abstract
This paper presents WEDNESDAY, a mutation pipeline that continues operating when cloud generation APIs fail by diverting to a deterministic local candidate generator. The system preserves AST-based semantic analysis, sandboxed behavioral regression, rollback, and structured metric logging even during API exhaustion events. We evaluate the pipeline on a complete mutation corpus and show that the system remains operational under rate-limit pressure, detects malformed code, and records reproducible performance metrics for each branch. In the current dataset, the pipeline processed 408 mutations, accepted 394, rejected 14, and completed with an average total latency of 205 ms.

## 1. Introduction
Mutation workflows that depend on remote model calls are fragile under rate limits, transient outages, and quota exhaustion. For a self-healing development assistant, that fragility is unacceptable because the core safety checks must still run when cloud services are unavailable. WEDNESDAY addresses this by separating candidate generation from candidate validation. When cloud generation fails, the system falls back to a deterministic local generator and still runs AST diffing, sandbox validation, rollback, and metric collection.

The main contribution is a resilient orchestration path that keeps the validation pipeline alive when the generation layer fails. A second contribution is a structured metrics layer that stores mutation-level telemetry in a dedicated relational table and exposes the data through CLI export and lineage inspection tools.

## 2. System Overview
The pipeline has four stages:

1. Detection and analysis: the system samples workspace, metabolic, and acoustic signals and produces a mutation plan.
2. Candidate generation: the system uses cloud synthesis when available, or a deterministic local fallback when the cloud API returns 429/503-style failures.
3. Validation: each candidate runs through syntax checks, AST semantic comparison, and sandboxed behavioral regression tests.
4. Persistence and rollback: the system logs branch outcomes, writes structured metrics, and restores the last verified brain when a candidate fails.

The implementation records each evaluated branch in `evolution_branches` and writes timing and classification data into `mutation_metrics`. The linked lineage inspection tool joins these tables on `mutation_id` to support reproducibility and auditability.

## 3. Experimental Setup
We evaluated the system using the current workspace corpus and the mutation scenario harnesses already in the repository. The paper-relevant artifacts are:

- `run_mutation_scenario.py` for a controlled mutation run
- `metrics_export.py` for summary and CSV export
- `show_mutations.py` for joined branch and metric inspection
- `consistency_audit.py` for linkage validation
- `plot_metrics.py` for figure generation

The current dataset was validated after backfilling historical rows and re-evaluating missing metric records. The final audit reports zero missing mutation IDs, zero missing metric rows, and zero orphan rows.

## 4. Results
Current summary statistics from the live database:

- Total mutations: 408
- Accepted: 394
- Rejected: 14
- Rollbacks: 0
- Average total latency: 205 ms

These results show that the pipeline is functioning as an always-on validation loop rather than a generation-only workflow. In the observed runs, the cloud API exhausted once and the system diverted to the local mutation engine without losing the AST or behavioral checks. The metric export and lineage tools now produce stable tabular data for analysis.

### Figure references

![Semantic latency histogram](plots/semantic_ms.png)

![Behavioral latency histogram](plots/behavioral_ms.png)

![Rollback latency histogram](plots/rollback_ms.png)

![Total latency histogram](plots/total_latency_ms.png)

![Accepted vs rejected](plots/accepted_vs_rejected.png)

![Top regression causes](plots/regression_causes.png)

## 5. Discussion
The strongest result here is resilience: when the remote generation layer fails, the pipeline does not stop. Instead, it continues with a local generator and preserves the validation pathway that actually protects correctness. This separation of concerns is important because the safety value comes from the validator, not from the model that proposes edits.

The second important result is measurement. By storing metrics in a dedicated table rather than burying them in JSON, the system can support reproducible plots, consistency checks, and lineage queries. That makes the dataset suitable for a methods section, an ablation table, and a short appendix of audit artifacts.

The main limitation is sample size. The current run set is enough for a strong prototype or workshop-style paper, but a stronger venue would want more scenarios, repeated trials, and explicit ablations comparing no fallback, fallback-only, and full validation.

## 6. Threats to Validity
- Small corpus: the current metrics reflect a limited number of runs.
- Environment dependence: latency values are sensitive to local machine load.
- Backfilled records: older rows required conservative reconstruction of missing IDs and metrics.
- Scenario specificity: the current demonstration emphasizes Python workspace mutation and rollback rather than a broader multi-repository benchmark.

## 7. Conclusion
WEDNESDAY demonstrates that a mutation pipeline can remain operational under cloud API failure without sacrificing semantic analysis or behavioral regression checks. The current implementation adds deterministic local fallback, structured metrics, lineage joins, and consistency auditing. The resulting system is credible as a paper prototype and is close to publication-ready for a workshop or demo venue, provided the evaluation is expanded with more runs and ablations.

## Appendix: Audit Status
The current consistency audit reports:

- Total branches: 408
- Total metrics rows: 408
- Missing mutation IDs: 0
- Missing metric rows: 0
- Orphan metrics: 0
- Multi-metric mutation IDs: 0

See `consistency_report.json` for the complete machine-readable result.
