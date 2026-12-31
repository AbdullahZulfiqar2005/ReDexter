# Antigravity prompt · Phase 1

Run the ReDexter Phase 1 smoke test in my private Google Colab account. Work from /home/abdullah/Preparation/ReDexter. Use the existing runs/ReDexter-Phase1.ipynb. Read benchmarks/colab/README.md before starting. If the notebook is missing, use python3 -m scripts.prepare_phase1 from the repository root to regenerate it from my saved original fixtures.

1. Upload only that private notebook to a fresh private CPU runtime. Keep Drive unmounted. Do not upload the repo, use GPU or model services, change code or edit the manifest. Keep all Android tools, APK builds and emulator processes in Colab. No GitHub Actions or local fallback.
2. Run its single code cell and monitor until it completes. The two owned APKs are embedded. Do not introduce external apps yet. Preserve any partial report if setup or a later stage fails. Do not replace a blocked device check with a pass.
3. Download results/reports.zip from the printed run directory if the automatic download fails. Save it under runs/phase1/<unique-run-id>/reports.zip in the shared workspace. Keep prior runs intact. Keep all files private. Do not commit artifacts or share credentials.
4. Read report.json and summary.csv. Report the runner revision, manifest SHA-256, tool versions, number of variants, per-app readable/total and editable/total method counts, no-op byte preservation, signing and redisassembly results, requested edits, blocked reasons, wrong-price control and device observations. Separate failures from blocked or unrun checks. Include the exact saved archive path. If the archive is unavailable, return the first error and the Colab log excerpt without secrets.

Stop after reporting the owned smoke test. Do not tune the compiler, expand the cohort or start another service.
