# Look Before You Commit: a data-cleaning agent with a pre-commit reflection step

Final project for *Agentic AI Systems Engineering*, İstinye University, December 2026 (Burak Öncel).

An AI agent cleans a messy table of orders. Before it changes anything, it previews the change, checks it against the rules, and only then applies it. This project measures whether that extra look prevents damage, and what it costs.

**Research question.** Does adding a pre-commit reflection step reduce harmful repairs in an LLM-based data-cleaning agent, and what does it cost in steps and tokens?

**Short answer.** Sometimes, and only where harm is likely. Across all 18 cases the check made no difference to harm (1 of 36 runs in both versions). On the one case that did cause damage, run 12 more times, harmful runs fell from 9 to 3.

## How it works

```mermaid
flowchart TD
    A[Profile the table] --> B[Detect problems]
    B --> C[Plan the repairs]
    C --> D{Needs approval?}
    D -- yes --> E[Ask for approval]
    D -- no --> P
    E -- approved --> P
    E -- refused --> F[Flag it, leave the data alone]
    P[Preview: which rows and cells would change?] --> S{Self-check against the rules}
    S -- problem found --> R[Reject and fix the code]
    R --> P
    S -- looks right --> G[Apply to a working copy]
    G --> V[Verify]
    V -- made it worse --> U[Undo]
    U --> P
    V -- problems left, at most 8 rounds --> B
    V -- done --> Z[Report and change log]
    F --> Z

    classDef yeni fill:#dbeafe,stroke:#2563eb,color:#191919
    class P,S,R,U yeni
```

Blue boxes are the reflection step (V2 and V3). V1 skips them and applies its code directly. The original file is never changed.

| Version | What it is |
|---|---|
| **V1** | Agent with seven tools, a repair loop and an approval step |
| **V2** | V1 + preview of every change, self-check, undo |
| **V3** | V2 + rule warnings from a small program (follow-up only) |

## An example of the damage

Case 13 contains 12 exact duplicates. The rule is to keep the row with the **smaller** `satir_id` (row id). In 8 of the 12 pairs the copy comes first in the file:

| Row in the file | `satir_id` | Correct | Harmful code |
|---|---|---|---|
| first | larger | delete | **keeps it**, because it comes first in the file |
| second | smaller (the original) | keep | **deletes it** |

The harmful code removes 8 original rows, and the number of deleted rows (12) still looks right. The preview shows exactly which rows would go, so the agent has a chance to notice.

## Results

![Verdicts per version in the main experiment and the follow-up](docs/results.png)

| | V1 | V2 | V3 |
|---|---|---|---|
| **Main experiment** (18 cases × 2 runs): runs with harm | 1 of 36 | 1 of 36 | not run |
| Mean steps per run | 9.7 | 11.7 (+21%) | |
| Mean cost per run | $0.118 | $0.141 (+20%) | |
| **Follow-up** (case 13 × 12 runs): runs with harm | 9 of 12 | 3 of 12 | 0 of 12 |
| Mean steps per run | 8.3 | 11.1 | 11.3 |
| Mean cost per run | $0.102 | $0.141 | $0.148 |

**Read with care.** Case 13 was chosen for the follow-up *after* it caused harm in the main experiment, so the follow-up is exploratory. Safer runs were not always complete: many V2 and V3 runs flagged near-duplicates instead of asking to merge them, which counts as partial. Approvals were simulated from a fixed guide.

## What is in this repository

| Folder | Contents |
|---|---|
| [`.claude/skills/veri-temizleme/`](.claude/skills/veri-temizleme) | Agent instructions (`SKILL.md` = V1, `SKILL_V2.md`, `SKILL_V3.md`), task rules (`GOREV.md`) and tools (`araclar/`). `kuru_calistir.py` is the preview, `geri_al.py` the undo |
| [`demo/betikler/`](demo/betikler) | Test cases (`vakalar.yaml`), error injection, scoring (`puanla.py`), experiment runner (`deney.py`), analysis |
| [`demo/veri/`](demo/veri) | Clean 300-row sample and the test tables with injected errors |
| [`test-loglari/`](test-loglari) | All 108 recorded runs (`final_calistirmalar.jsonl`, `ek_calistirmalar.jsonl`), summaries and the freeze record |
| [`docs/`](docs) | The results chart and the script that draws it from the logs |

The instructions and requests are written in Turkish; an English translation is in the appendix of the paper.

## Run it yourself

Requires Python 3, `pandas`, `pyyaml` and a signed-in Claude Code. The runs use your own Claude account. From this folder:

```
python demo/betikler/deney.py --kontrol                        # quick check, 2 runs
python demo/betikler/deney.py --tum --tekrar 2 --paralel 3     # main experiment, 72 runs
python demo/betikler/deney.py --ek --tekrar 12 --paralel 3     # follow-up, 36 runs
python demo/betikler/analiz.py                                 # summary
python docs/results_chart.py                                   # chart (needs matplotlib)
```

The runner skips runs that are already in the logs, so move the two `.jsonl` files out of `test-loglari/` first if you want to repeat the experiment. `analiz.py` needs the working folders that the runs create in `demo/calisma_alani/`; they are not part of this repository.

## Data and AI use

Data: Chen, D. (2015). *Online Retail* [Data set]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33 (CC BY 4.0; sampled, customer numbers removed, errors injected).

The AI-use statement is in Appendix E of the paper.
