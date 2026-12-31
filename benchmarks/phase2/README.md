# Phase 2 · Five external APKs

[First results](RESULTS.md) · [Protocol](protocol.json) · [Research notes](../../docs/research/RESEARCH_NOTES.md) · [Evaluation rules](../NEXT.md)

## Selection and freeze

The protocol was committed as `da9c5a9` before running the compiler. It uses the unchanged compiler and runner from `5de054e`. The public protocol contains only upstream metadata, fixture identifiers, tasks and expectations. The executable copy, downloaded APKs, logs and signed variants stay private.

We used the cached [F-Droid](https://f-droid.org/) index identified by the SHA-256 in the protocol. We chose five small open-source projects from distinct upstream accounts with source available for the selected releases. The selection favored standalone Android UIs with offline tasks and no native libraries listed. It excludes earlier development and transfer families, the owned demos, apps needing accounts, split installs and quick-settings-only apps. Five files labeled realworld_unseen were already in the development set. Folder names alone do not establish independence.

This is a developer-selected pilot. We inspected upstream source to define the edits. We did not first check whether the corresponding method or literal survived in the APK. Failure to find a target counts against the task. No substitutions, compiler changes or task changes are allowed in this run. All five tasks concern text. The design cannot estimate support for arbitrary APKs, native code, multi-DEX apps or arithmetic edits.

| App and source | Requested observation | Additional check |
|---|---|---|
| [Heading Calculator](https://github.com/eugmes/headingcalculator/tree/eb135c97c936f08451613061ffb908bf9d0aa806) | 0 becomes [0] | TC stays visible after restart. The negative must show x0 and fail the [0] check. |
| [Simple Chess Clock](https://github.com/simenheg/simple-chess-clock/tree/ee60714e514d1afcca5f348e605f45d5a0668f3d) | 10:00 becomes 10:00 min | Both displays stay equal and stopped before a tap. |
| [Clean Timer](https://github.com/mzhang/cleanTimer/tree/7a40422938e95f276760c8c0b1037d469abb6897) | Go! becomes Solve! | Check inspection, advancing time and stop. |
| [Page](https://github.com/8izzle/page/tree/404d51bb2a01d544a4c513738c2f49daba869352) | Clear inserts Draft | Append z after clearing. |
| [PhoneFoneFun](https://github.com/quaap/PhoneFoneFun/tree/v1.3) | Hang-up inserts Bye | Digit entry and ring must remain unchanged. |

Use fresh installs, English locale, no network or personal data and the same disposable device for every arm. The runner can check only launch and restart text for the first two apps. Clock multiplicity and motion need separate checks. The remaining three scenarios are written protocols pending UI adapters. No behavior credit for missing checks.

## Run from the repository root

Use a full Git checkout containing the frozen revision. The first command packs only tracked Python modules and the protocol. The second runs a fresh private Colab CPU session without Drive. Keep the session until receipt verification is complete.

```sh
python3 -m scripts.prepare_phase2
colab new --session redexter-phase2
colab exec -s redexter-phase2 -f runs/phase2/job.py --timeout 900
```

Use the printed pilot directory as PILOT. Choose a fresh local destination for each run. A nonzero exit can indicate a failed comparison even when a complete receipt is available.

```sh
colab download -s redexter-phase2 "$PILOT/private.zip" runs/phase2/private.zip
python3 -m scripts.check_phase2 runs/phase2/private.zip
python3 -m scripts.diagnose_phase2 "$PILOT" > runs/phase2/diag.py
colab exec -s redexter-phase2 -f runs/phase2/diag.py --timeout 600
colab download -s redexter-phase2 "$PILOT/diagnosis.json" runs/phase2/diagnosis.json
colab stop -s redexter-phase2
```

The verifier checks enrollment, JSON and CSV status and stage, aggregate counts, APK and DEX hashes, and unchanged non-signature payloads against each original. It requires a complete artifact set for the reported builds. Signature verification and Smali comparisons are recorded by Colab. A matching receipt alone cannot establish behavior. Keep signed variants private, including builds that failed later comparisons. Never reuse these disposable signatures for distribution.
