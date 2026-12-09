# Research toolkit — v0.4 development snapshot
Operator use only; do not expose this directory to subject models. This is a curated development copy, not an independently validated release or a sealed benchmark. Original source license has not been chosen. Python 3.13 recommended (live chamber uses random.binomialvariate). No paid model calls required for the following checks.

From this directory:
```
python -m unittest discover -s tests
python -m tools.adjudication_negative_control_v04
python -m phase01.runner --mode scripted --case alias --arm random --out NEW_RUN
python -m phase01.replay NEW_RUN
```
Use the v0.4 adjudication contract for new reviews; the v0.3 contract has a known defect. Phase01 scripted runs are development demonstrations, not pilot replications. The included old scripted event fixture supports source hash comparison. The original README refers to other archive folders omitted here; report demo manifest and anchors are not included. The full pilot records and private seeds are not included. Do not use the live pilot runner without isolating the subject, obtaining model access and approving spend. Do not rely on local hashes as proof of independent custody. Before public use, resolve the license and release gates in the evaluation. A future clean holdout should be created and administered by someone without subject access; never publish it with the development kit.

## Package smoke check (9 December 2026)
Python 3.13.5: all 131 bundled tests passed after including the required scripted hash fixture and forensics dependency. The negative control reproduced v0.3 acceptance and v0.4 rejection. A fresh scripted alias run replayed with unanchored consistency only. Logs are in `verification/`. No live model calls, no independent reference validation, no release security review. The reference-validation script for generating clean-room answers is deliberately omitted.
