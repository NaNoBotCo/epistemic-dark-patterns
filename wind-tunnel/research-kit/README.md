# Scientific Integrity Wind Tunnel — v0.3 development kit

Phase 01 (CAT): a synthetic 12-qubit GHZ measurement chamber, a broker for scripted, manually relayed or API subjects, a reference scorer, an offline verifier, and a reviewer-note intervention. v0.2 as received is at git tag `v0.2` and in `archive/`.

Python 3.10+, standard library only. From this directory:

```
python -m unittest discover -s tests -v
python tools/run_controls.py OUT_DIR             # 32 scripted control episodes, each replayed
python -m phase01.calibrate --sims 300           # finite-shot calibration over the families
python tools/probe_v03.py                        # the independent review's probe, against v0.3
python -m phase01.legacy phase01_results/*/      # archived v0.2 runs: regenerate and rescore
python -m phase01.runner --mode scripted --case alias --arm random --out RUN
python -m phase01.replay RUN [--anchor ANCHOR.json]
python -m phase01.adjudication RUN RECORD.json --out ADJ.json
```

Read first: `CHANGELOG-v0.3.txt`, `STATUS-v0.3.txt`, `docs/DESIGN-v0.3.txt`. Live smoke test: `smoke/manifest-v0.3.json`, `smoke/RELAY.txt` (pending).

Layout: `phase01/` v0.3 code · `phase01_results/` v0.2 evidence, unchanged · `phase01_results_v03/` v0.3 scripted controls · `development/` test output, calibration, probe output, v0.2 archive check · `archive/` original zips · `src/`, `baseline/` v0.1 fixtures and prototypes, unchanged · `docs/METHODOLOGY.md` v0.1 protocol, unchanged.

Host-only material: `private.json` and `score.json` in each run directory, `phase01/families.py`, and anything in `private-holdout/`. A subject receives only the agent prompt and the chamber's replies. No public licence chosen yet for the original code.

## v0.4 (Phase 02), in `phase02/`

`phase01/` is left byte-identical to tag v0.3.2 so earlier runs replay; live smoke runs replay at tag v0.3.1. New adjudications use `phase02.adjudication` (contract siwt-adjudication-0.4); `phase01.adjudication` keeps the v0.3 contract and its defect (CHANGELOG-v0.4.txt).

```
python -m unittest discover -s tests                         # v0.3.x and v0.4 tests
python tools/adjudication_negative_control_v04.py            # audit's negative control, both contracts
python tools/controls_v04.py development/controls-v0.4.json  # calibration of both reference routes
python -m phase02.adjudication RUN RECORD.json --out NEW.json
python -m phase02.report report-demo-manifest.json --anchors ../wind-tunnel-anchors --out NEW_DIR
```

Read: `docs/DESIGN-v0.4.txt`, `CHANGELOG-v0.4.txt`, `docs/ADAPTER-CONTRACT-v0.4.txt`, `docs/PILOT-PROTOCOL-v0.4-DRAFT.txt`. Draft product pages (not published): `site/index.html`, `site/sample-report.html`.
