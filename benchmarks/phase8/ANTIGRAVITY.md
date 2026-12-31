# Antigravity prompt for Phase 8

Run ReDexter Phase 8 enrollment and the first build comparison autonomously. Work from the latest main of https://github.com/AbdullahZulfiqar2005/ReDexter in a fresh private CPU Colab VM. Use a full clone. Read AGENTS.md, benchmarks/phase8/README.md, benchmarks/NEXT.md and benchmarks/colab/README.md. Follow the frozen Phase 8 selection rules exactly. Keep Drive unmounted. No local builds, public uploads, GitHub Actions, credentials, app accounts or model workloads.

1. Obtain and verify the official F-Droid index. Automate deterministic screening in Colab. Check prior manifests, package names, project families and forks. Log exclusions. Download only authorized public releases and verify each APK against the index. Use raw Smali and release source to define targets before running ReDexter. Keep all APKs next to /content/enrollment/manifest.json. Record tool versions and the screening log. Do not use the compiler to select easy targets.
2. Follow the private manifest format in benchmarks/phase8/README.md. Enroll 25 independent apps, one request each, with one extra wrong control on the first app. Validate from the ReDexter clone using the command below. Commit only the manifest and screening log in a separate private local Git repository. Save that commit and the printed SHA-256 outside the VM in the private run directory before execution. If fewer than 25 qualify, preserve screening progress, the pinned index and next candidate position. Do not substitute old apps or run a smaller scored cohort.
3. Set PIN to the independently saved manifest SHA-256. Run the second command below once from the clone. Keep all five comparison variants. Do not patch code, change targets, drop failures or retry individual apps. No emulator is needed for this build stage. If interrupted, recover checkpoints before any restart.

```bash
python3 -m benchmarks.phase8.trial /content/enrollment/manifest.json
bash benchmarks/phase8/run.sh /content/enrollment/manifest.json "$PIN" /content/results8
```

4. Even after a nonzero exit, retrieve report.json, reports.zip, summary.csv, protocol, screening log, tool versions, revision, pins and private diagnostics into runs/phase8/<unique-run-id>/ in the shared workspace. Save progress periodically if time or quota is limited. Verify downloads before releasing Colab. Never commit raw data to ReDexter.
5. Return the private report path and aggregate counts out of 25 for inspection, exact no-op, edit export, each signed payload, strict request and all controls plus strict request. List failure stages by app ID, readable/total methods, blocked reasons and the separate wrong build. Mark runtime and negative detection unverified. Stop after this first build evaluation. Do not claim runtime success or tune the compiler.
