# Vidhyut V6 — Floating Assistant and Self-Upgrade

## Floating desktop assistant

- When the main Vidhyut window is minimized, a small always-on-top `V` button appears at the bottom-right of the primary display.
- Clicking it opens a compact Quick Ask panel.
- Type a question and press **ANALYZE SCREEN**. The panel hides, Vidhyut captures the primary display after a short repaint delay, and attaches that screenshot to the existing Gemini conversation.
- The floating button shows a short preview of Gemini's answer. **OPEN APP** restores the full Vidhyut window.
- The screenshot is captured only after the user explicitly presses Analyze. There is no background screen capture, keystroke monitoring, or silent observation.
- The feature requires a configured Gemini API key and an active internet connection. It captures the primary display, not every monitor.

## Self-upgrade

The existing Dev Agent self-upgrade workflow is retained:

1. Select the complete Vidhyut source folder as the Dev Agent workspace.
2. Scan source and run automated tests.
3. Approve the self-update build/staging operation.
4. On Windows, build a new onedir executable and stage it beside the dedicated install folder.
5. The helper waits for Vidhyut to be closed normally, backs up the previous install, swaps the staged build, and starts the new executable.
6. If the new process exits during the startup health window, the helper restores the previous folder.

The updater does not force-kill Vidhyut, request administrator elevation, bypass Windows security, or download and execute untrusted updates. It is limited to a dedicated user-writable install folder named `Vidhyut` containing `VIDHYUT.exe` and the install marker. Self-upgrade cannot be exercised on non-Windows hosts; test it on the target Windows 10 machine after building the onedir release.

## Verification notes

- Python source compilation: passed.
- Existing unit-test suite: 42 tests passed.
- GUI runtime smoke test: not run in this build environment because PyQt6 is not installed here. The floating widget must be checked on the target Windows 10 PC.
