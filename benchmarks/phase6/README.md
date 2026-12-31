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
