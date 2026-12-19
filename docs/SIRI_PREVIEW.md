# Siri developer preview

CutNotes reports coarse state from the existing store. A recording is reported as active or paused only after the CLI emits the corresponding progress stage. File paths, session names, transcripts and progress text stay in the app.

With a completed session open, try “Show notes for the first fifteen minutes
in CutNotes” or “Review notes without timecodes in CutNotes.” The first
shows a list. The second lets you step through one observation at a time.
The CLI selects transcript observations by cut time. General observations
may intentionally lack a time. The app requests local authentication, keeps
text on screen and never changes the notes. See [the protocol](CLI_PROTOCOL.md).

Each new action lives in the app target. It requires an Apple silicon Mac,
the preview compilation flag and the 27.3 App Intents SDK. The whole
declaration is available from macOS 27.3. The app still targets macOS 15.0.
Normal builds omit the Siri actions. This change leaves release assembly, updater,
permissions and the pinned Platform revision alone.

## Development check

Set `PLATFORM` to a local Platform checkout containing the Siri test tools.
Run from the repository root on macOS 27.3 with Xcode 27.3 or later.

```sh
swift test --package-path macos --scratch-path "$(mktemp -d)" --disable-automatic-resolution -Xswiftc -DSIRI_PREVIEW --filter SiriPreviewTests
node "$PLATFORM/scripts/check-swiftpm-siri.mjs" macos CutNotes CutNotesApp 15.0 CutNotesStatusIntent ReviewCutNotesRangeIntent ReviewUntimedNotesIntent
```

The probe builds the Swift executable and extracts the metadata in a fresh
temporary directory. It checks the tool identifiers, macOS 27.3 availability
and the binary minimum. This does not assemble or install a complete app.
For a live test, include the source in the development app target using
Platform's `SiriPreview.xcconfig`. Use the app's own resources and entitlements,
check the embedded profile, and test on a dedicated Mac with fictional data.
Keep the flag off for ordinary builds and to roll back.
