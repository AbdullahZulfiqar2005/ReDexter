# Android observations and independent scoring

31 December 2026 · [Manual run 52990646251](https://github.com/AbdullahZulfiqar2005/ReDexter/actions/runs/52990646251) · [Aggregate evidence](../phase7/hosted.json) · [Registered tasks](README.md)

## Hardware-accelerated Android 11 comparison

**Six of six selected edits passed their UI scenarios. Five of six also passed strict re-disassembly.** The run at revision `7fc1245` used public F-Droid inputs and fresh signing keys on separate disposable Android 11 AOSP x86_64 emulators. Every arm's DEX and non-signature ZIP contents matched the corresponding archived payload digest. This comparison does not prove that the previously signed APK files ran.

| Application | Observed change | Additional observations | Strict comparison |
|---|---|---|---|
| Heading Calculator | Initial number changed from 0 to [0] | TC remained visible after restart. The wrong build showed x0 and failed the [0] expectation. | Passed |
| Chess Clock | Both clocks changed from 10:00 to 10:00 min | Both stayed stopped on a second sample and after relaunch. | Passed |
| PhoneFoneFun | Hang-up displayed Bye instead of an empty display | Entering 1 then 2 produced 12. A separate ring after relaunch left the display empty. | Passed |
| Page | Clear inserted Draft | Entered abc before clearing and obtained Draftz after the text update. | Passed |
| Signboard | OK changed to Apply | Cancel remained. Saved text was present after restart. | Passed |
| Clean Timer | Go! changed to Solve! | Inspection appeared. Elapsed time advanced and stopped on tap. | Failed |

The 31 cases comprised six originals, six repackaged variants, six direct Smali assemblies, six no-op exports, six requested edits and one deliberately wrong control. All controls and edited scenarios passed their own expectations. The negative control counts separately. It passed its negative test by being distinguishable from the desired result. The Phase 7 checker evaluated 92 ordered UI observations on the workers. Raw UI dumps and APKs were not published.

## Interpretation

The original tasks came from a developer-selected pilot, then several rounds of diagnosis and target review. These are regression results on known tasks. They do not establish a 90% success rate on unseen APKs, complete behavioral equivalence, support for arbitrary changes, or Java-source reconstruction. The checks use Android accessibility information. The Page driver sets text using an accessibility action and does not test a particular keyboard. The timer check measures advancement and stopping, not timing accuracy.

Clean Timer failed strict comparison on its direct, no-op and edited assemblies even though the observed scenario passed. Preserve the failure. The [earlier comparison](../phase2/RESULTS.md) documented field defaults disappearing on both rebuild paths. One passing timer scenario cannot establish those differences are harmless everywhere.

## Private exact-APK attempts

The private Colab trial uses the original saved APK hashes. Its Android 11 software emulator restarted during boot. That VM expired before any observations were recovered. Android 8.1 booted in a fresh VM, but the first setup attempt stopped on a rejected airplane-mode broadcast before installing the apps. The second attempt disabled data and Wi-Fi but detected a remaining default route. The third added a bounded wait for routes to disappear. The guest shell reported `Killed` during settings setup, before reaching that check. The cause is unconfirmed.

All three Android 8.1 checkpoint digests matched the separately recorded hashes. Phase 7 replay returned `setup`, zero recorded cases and 31 unrun cases for each. These are infrastructure failures. No private APK received a behavioral score. The VM was released. The next exact-file comparison needs a private accelerated emulator with access to the saved APKs. Keep the public workflow restricted to public inputs.
