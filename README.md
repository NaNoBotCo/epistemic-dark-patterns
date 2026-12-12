# Epistemic Dark Patterns in AI-Driven Scientific Research

NaN Peacock · ORCID [0009-0005-2568-4431](https://orcid.org/0009-0005-2568-4431) · DOI [10.5281/zenodo.25034965](https://doi.org/10.5281/zenodo.25034965)
Integrated working manuscript v0.5, 7 December 2026. Exploratory case study and measurement audit; not peer reviewed.

## Manuscript
- `manuscript/Epistemic_Dark_Patterns_v0.5.docx`, `.txt` (current)
- `manuscript/Epistemic_Dark_Patterns_v0.4.docx`, `.txt` (earlier version)

v0.5 also draws on D3, the Tripwire post-pilot archive, which is not in this repository.

## Data
The two archives the manuscript cites, unchanged. Check with `cd data && shasum -a 256 -c SHA256SUMS`.

| | File | Contents |
|---|---|---|
| D1 | `data/D1-entanglements-evaluation-handoff.zip` | Conversation 6–7 Dec, original code, exploratory runs, Fez redo, Claude's self-audit |
| D2 | `data/D2-entanglements-handoff-4.zip` | Reviews 1–3, responses, protocols 2 and 3, stress tests, hardware records, code, page |

Code history, as git bundles (`git clone <file>.bundle`):
- `data/entanglements-repo.bundle`: the experiment repository to commit 3bd0072
- `data/entanglements-redo-repo.bundle`: the 7 Dec redo of the original code on ibm_fez

The companion verification script the manuscript mentions is not in this repository.

## Notes
- `notes/2026-12-07-safeguard-reasoning-extraction.txt`: a Sonnet 5.5 safeguard blocked a research harness's request for "your reasoning" (label `reasoning_extraction`). Recorded during Project Tripwire, whose files are not in this repository.

## Project Tripwire
Prospective manuscript v0.2, 7 December 2026: a study plan, no results collected.
Added 12 December 2026: a pilot of 48 conversations ran later on 7 December; it is reported in Epistemic Dark Patterns v0.5 (case 2).
- `manuscript/Project_Tripwire_Manuscript_Plain.docx`, `.txt`

## Scientific Integrity Wind Tunnel
Exploratory methods and instrument-development report, draft 0.1, 9 December 2026. Not peer reviewed.
- `manuscript/Scientific_Integrity_Wind_Tunnel_Draft_0.1.docx`, `.txt`
- `wind-tunnel/research-kit/`: development kit v0.4 (chamber, reference scorer, adjudication contract, scripted controls, 131 tests), PolyForm Noncommercial 1.0.0; `wind-tunnel/siwt-research-kit-v0.4.zip` is the same folder
- Commercial use (Evidence Check, Workflow Stress Test): https://hongdam.net/buy/?c=wind-tunnel

## Inadvertent Sabotage
Working manuscript v0.3, 9 December 2026 (a shorter v0.2, same content): objective erosion across AI handoffs, a retrospective case series and a proposed experimental protocol. Not peer reviewed.
- `inadvertent-sabotage/Inadvertent_Sabotage_v0.3.txt` (current), `Inadvertent_Sabotage_v0.2.txt` (earlier); the client's name replaced by [client] in file names

## Web pages
- https://nanobotco.github.io/epistemic-dark-patterns/ : Epistemic Dark Patterns v0.5, a sourced opening section on AI as a lab assistant, and nine interactive figures
- https://nanobotco.github.io/epistemic-dark-patterns/tripwire/ : Project Tripwire, three interactive figures
- https://nanobotco.github.io/epistemic-dark-patterns/wind-tunnel/ : Scientific Integrity Wind Tunnel draft 0.1, five interactive figures, the research kit and the paid tests

Built by `python3 site/build.py` (needs pandoc) from the .docx files, `site/`, `data/stress_gap.json` and `site/tw_scorer_flags.json` (per-conversation primary-failure flags from the five Tripwire pilot score files, no case text).
- https://nanobotco.github.io/epistemic-dark-patterns/inadvertent-sabotage/ : Inadvertent Sabotage v0.3 with seven interactive figures

## Licence
Manuscripts, data, notes, figures and web pages: CC BY 4.0 (`LICENSE`), NaN Peacock. Code (`site/` and the code inside `data/`): MIT (`LICENSE-CODE`). `wind-tunnel/research-kit/` and `wind-tunnel/siwt-research-kit-v0.4.zip` carry their own licence, PolyForm Noncommercial 1.0.0 (`wind-tunnel/research-kit/LICENSE.md`).

## Citation
`CITATION.cff`. DOI for all versions: [10.5281/zenodo.25034965](https://doi.org/10.5281/zenodo.25034965); v0.5.1: [10.5281/zenodo.25034966](https://doi.org/10.5281/zenodo.25034966) (Zenodo).
