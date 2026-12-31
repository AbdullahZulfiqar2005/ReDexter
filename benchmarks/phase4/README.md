# Phase 4 · String target discovery

## Protocol before execution

Use the original [Phase 3 pins](../phase3/protocol.json) without editing their tasks. Scan the three blocked apps and one known positive control, Chess Clock. These are development regressions informed by earlier diagnostics. No accuracy estimate or new APK build is intended.

- Heading Calculator should surface the format string in the same class under a different method name.
- Signboard should surface the exact OK constant outside the expected activity.
- PhoneFoneFun should report the three empty literals in the expected method and block all three.
- Chess Clock should recover the expected unique format string in the expected method.

Report the partition, class, method, source line, neighboring instructions, scope of the match and eligibility for human review. Do not guess equivalence or change a target automatically. Preserve all earlier failures. Test actual plan creation and export on owned source only. Keep disassembly and raw context private.

## Results · 31 December 2026

[Checked summary](results.json) · [Previous build trial](../phase3/RESULTS.md) · [CLI guide](../../docs/rsmali/README.md#find-a-string-when-a-method-name-has-changed)

The private Colab CPU run used revision 04ecf10. It checked the original APK hashes, package identities and signatures, then disassembled four apps. All 97 classes were scanned. Seven exact occurrences were reported, three with eligible mapped sites. No external plan was generated, applied, assembled, signed or run on a device.

| Project | Classes | Locations | Review outcome |
|---|---:|---:|---|
| Heading Calculator | 23 | 1 | The expected method is absent. In the same class, method a takes an integer and returns a string. The next call formats text with the matching literal. |
| Signboard | 35 | 1 | The expected method is absent. Another class uses OK in its long-click handler immediately before the positive dialog button call. |
| PhoneFoneFun | 17 | 4 | All three empty strings in the requested click handler remain blocked as duplicates. The fourth location is in a constructor with no mapped field. |
| Chess Clock | 22 | 1 | The positive control surfaced the original method and format string exactly. |

Both missing-name cases now have a location for human review. The method names and nearby calls support the proposed interpretation but do not establish semantic identity or runtime success. The control and duplicate outcomes matched expectations. Selection used earlier diagnostics, so these are regression checks. No Phase 3 edit result has been revised.

## Reproduction

From a full Git checkout, prepare the archive locally. Run the generated Python file in a fresh private Colab CPU session with no Drive mount. The job is read-only toward the apps. It downloads original releases from F-Droid, checks their pins and saves reports under a fresh temporary directory. Set DISCOVERY to the remote directory printed at launch.

```sh
python3 -m scripts.phase4
colab new -s redexter-phase4
colab exec -s redexter-phase4 -f runs/phase4/job.py --timeout 900
colab download -s redexter-phase4 "$DISCOVERY/private.json" runs/phase4/private.json
python3 -m scripts.phase4 runs/phase4/private.json
colab stop -s redexter-phase4
```

Use fresh destinations on retries. The local summary checks enrollment, query pins, complete counts, candidate hashes, decoded literals and duplicate blocking. It cannot establish that the disassembler found every occurrence. Keep private reports out of Git because they contain source lines. The prior APK trial and UI evidence remain separate.
