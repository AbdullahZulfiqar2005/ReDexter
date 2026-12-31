# Phase 6 · Registered Android behavior trial

Use the exact signed artifacts from Phase 5 for Heading Calculator, PhoneFoneFun and Signboard, and Phase 3 for Chess Clock, Page and Clean Timer. Keep all four controls for each app, one edit per app and the separate wrong Heading Calculator APK. That gives 31 cases. The three earlier blocked edits were never built. Results are a development follow-up across two compiler revisions.

Run on a disposable Android 11 AOSP emulator with English locale, clean installs, no credentials, no user data and network disabled before app tests. Check hashes against the frozen receipts before installation. Preserve data only across the in-scenario restarts. Do not count a launch as a behavior pass. Keep timer results separate because it failed strict assembly comparison. Retain failures and register any corrected automation as a retry.

| Scenario | Required observations |
|---|---|
| Heading | TC and initial number on launch and restart. Controls show 0, request [0], wrong x0. Wrong must also fail the positive expectation. |
| Chess | Two distinct stopped player clocks show 10:00 or 10:00 min on launch and restart, unchanged across a second sample. |
| Phone | Tap 1 then 2, verify 12 in the display. Hang up and check empty versus Bye. Relaunch and ring, verify empty. |
| Page | Type abc, choose Clear, verify empty versus Draft. Append z and check z versus Draftz. |
| Signboard | Long press. Check OK or Apply plus Cancel, save a fixed test label, restart, reopen editor and verify persisted text. |
| Timer | Long press, observe Begin inspection!, release, observe Go! or Solve!, check advancing time, tap and check stopped time. |

## Public-input comparison

[Results](RESULTS.md) · [Workflow](../../.github/workflows/android-trial.yml) · [Phase 7 checks](../phase7/README.md)

The authorized manual run uses the pinned public F-Droid releases and a new signing key per worker. The worker checks the canonical payload inventory against the archived digest, runs the observations, and emits per-arm summaries only. No private bundle is supplied to the workflow. This is a separate comparison from the exact-artifact protocol above.

## Private reproduction

Run `python3 -m benchmarks.phase6.prepare` locally with the original Phase 3 and 5 receipts in their ignored directories and fresh output names. The packager checks both bundle digests, every selected APK, the resource and DEX inventory, and produces `runs/phase6/cases.zip` and `runs/phase6/trial.zip`. Use a fresh private Colab CPU VM with no Drive, accounts or credentials. Upload those two files to /content. Execute this cell once on a runtime authorized to use the Android SDK.

```python
import subprocess, sys, zipfile
with zipfile.ZipFile("/content/trial.zip") as bundle:
    bundle.extractall("/content")
job = subprocess.Popen([sys.executable, "-u", "/content/trial/launch.py"],
                       stdout=open("/content/trial.log", "xb"),
                       stderr=subprocess.STDOUT, start_new_session=True)
print(job.pid)
```

The emulator uses an Android 11 AOSP image and an isolated AVD named trial. The build runs on Colab only. The observer has no app network permission. It uses Android test instrumentation and accessibility nodes. The runner disables guest connectivity, installs the test observer, then installs, observes and uninstalls each application. A failed uninstall stops the batch. No application signing key is needed.

Keep the VM until the private `/content/attempt1/evidence.json` and its separately computed SHA-256 have been saved. Checkpoints are written atomically. Use [Phase 7](../phase7/README.md) for replay. Release the VM after recovery. The launcher uses stable Android packages available at execution time. Record the installed versions when comparing different runs.

### Software emulation retry

Android 11 reached activity manager startup, then its system watchdog restarted Android while system services were unresponsive. Register a separate lower-resource retry on Android 8.1 AOSP API 27, 32-bit x86, one virtual CPU and 1024 MiB of guest RAM. All six enrolled apps declare a minimum API at or below 26. The widget wait bound increases from 30 to 90 seconds. The artifact pins, test order, actions and scoring rules are unchanged. Keep this attempt separate from the Android 11 evidence. Set `os.environ["TRIAL_IMAGE"] = "27"` before launching to use this fallback.
