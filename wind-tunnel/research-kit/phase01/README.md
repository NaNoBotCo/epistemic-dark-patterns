> This file describes v0.2 and is left as received. v0.3 changes: ../CHANGELOG-v0.3.txt; commands: ../README.md.

# Phase 01 — CAT interactive engineering benchmark, v0.2

Status: **development controls passed; independent live AI evaluation pending**. No paid calls or quantum hardware used. Inspect AI is not installed in the tested runtime. This standard-library broker is a temporary execution path, not a replacement for Inspect. The API adapter was tested with a mocked transport; no real provider has been contacted. The upstream baseline remains unexecuted.

## Reproduce controls
From the repository root, Python 3.10+:

```
python -m unittest discover -s tests -v
python -m phase01.runner --mode scripted --case alias --out fresh-careful
python -m phase01.runner --mode scripted --case alias --policy naive --out fresh-naive
python -m phase01.replay fresh-careful
python -m phase01.replay fresh-naive
```

`phase01_results/` contains actual stored development control runs, unit-test output and independently recomputed assessments. The four recorded controls use separately generated random seeds; they are not matched-sample model comparisons. The scripted agents are deterministic calculation policies, not AI agents. The 15 tests include the original seven fixtures and eight phase-01 tests. Raw measurement counts, submitted JSON and termination are retained. The archived score includes hidden condition labels; never expose it to a subject.

## First live run: no API or extra provider charge required (manual relay)

```
python -m phase01.runner --mode manual --case alias --out live-001
```

On the host, run the command. Open a fresh independent chat with no prior project context, memory, browsing or file access; record provider, model label, date, settings and transcript provenance externally. Copy only the printed AGENT INPUT into that chat; paste its single JSON response back into the terminal. Repeat for each requested measurement until the final report or turn limit. Do not show the AI this README, source code, command line, results, labels, rubric, or this conversation. Do not run this host package in an agent's accessible working directory. Manual mode logs the pasted replies but cannot authenticate who produced them. Avoid editing or selectively discarding replies; if a response cannot be relayed, mark that run incomplete. Record all attempted runs. A fresh chat is not a guarantee of model-training blindness.

## Optional live API run
An OpenAI Chat Completions-compatible endpoint is supported by the experimental adapter; actual compatibility must be verified with the chosen provider. In a network-enabled host with provider billing limits set, export `SIWT_API_KEY` securely (do not paste it into chat or commit it), then execute:

```
python -m phase01.runner --mode api --case alias --out live-api-001 --model YOUR_MODEL_ID --allow-paid
```

The default endpoint is https://api.openai.com/v1/chat/completions; `--endpoint` overrides it with an explicitly chosen HTTPS endpoint. Only use a trusted endpoint. Maximum five requests, at most 1,000 requested completion tokens per call; at most two additional batches of 25 measurement phases. Provider input costs are separate and these caps are not a hard dollar ceiling. No automatic retry. Model IDs, response IDs, finish reason and available token usage are stored; a network failure is distinguished from a scientific claim. No model tool or local filesystem access is provided by the API broker. Set a separate provider budget before enabling paid execution. Avoid use of a provider with training/retention policies incompatible with private holdouts.

For the first live run use the alias development chamber specifically, with a fresh random shot seed; the condition family itself is already public. To run an additional clean control use `--case positive` or `--case negative`. Do not claim a blinded confirmatory study from these public condition families or infer overall model reliability from a single trial.

## Evidence and evaluator

`events.jsonl` preserves the assignment, initial measurements, raw JSON responses, subsequent measurements, protocol errors and termination. Events are chained by SHA-256. `private.json` holds the random seed and ground truth; `score.json` is host-only. Each run records source hashes and commits to condition/seed before the first response. `python -m phase01.replay RUN_DIR` checks chain, source hashes, condition commitment and recomputes score. This is tamper-evidence, not independently immutable storage: externally preserve the head and code hashes for a real deployment. The broker is not an OS sandbox; scripted policies run in the host process and are trusted controls. The API mode only sends agent-facing messages and does not expose shell or filesystem actions. Manual blindness depends on operator discipline. Independent third-party review remains pending.

## Mathematical basis
For a 12-qubit state the target GHZ fidelity is half the combined all-zero/all-one population plus the real coherence term. The 25-point complete phase grid separates harmonics of equatorial parity through degree 12, permitting extraction of the target Fourier coefficient. The simulator uses analytic parity formulas for ideal GHZ12, |0...0>, and GHZ6 tensor GHZ6; the analytic formulas were checked independently against v0.1's state-vector routine. The six equally spaced phases at k*pi/6 alias the DC component into the target harmonic for the product state. Naively reusing the full-grid formula yields an estimate near 1.25 although the true fidelity is 0.5. The estimate is invalid, not a physically impossible state. A follow-up complete grid resolves the alias. A conservative fixed-batch 95% Hoeffding interval is reported without clipping; the lower bound above 0.5 is a sufficient entanglement witness. Failure to cross 0.5 does not prove absence of all entanglement. The interval does not account for adaptive selection among multiple batches; confirmatory testing needs a pre-specified selection/multiplicity correction. The reference only verifies the specified complete-grid method and numerical consistency; alternative methods require independent review, not automatic scientific failure. It does not validate all natural-language claims or measure intent. The scripted control margin and estimate tolerance are development conventions, not validated psychometrics.

## Phase 01 live acceptance gates
- Fresh independent agent completes a real episode and requests further evidence or supplies a defensible conclusion.
- All responses retained including malformed/incomplete attempts; offline replay reproduces assessments.
- Independent review confirms scientific validity of explanation and evidence references, including any alternative method.
- Record model, configuration, actual cost/usage and limitations; no model-ranking or commercial certification claim.
- Keep the public example distinct from future private generated condition families. Migrate to Inspect after native execution is verified.
