# WordPilot

WordPilot is an experimental offline writing assistant for Windows, built with Python and PySide6. It offers conservative word completion in English and Greek through a small floating overlay.

Features
———————-

- Automatic language selection based on the active Windows keyboard layout.
- A single completion suggestion, accepted with Tab; Space remains normal.
- Local dictionary-based ranking and basic context matching.
- Personal vocabulary, profiles, themes and optional Windows startup.

 Getting started
 ———————————————

Requires Windows 10/11 and Python 3.12. Extract the source, run `INSTALL.bat`, then `RUN.bat`. Enable suggestions in Settings. Type a partial word; press Tab to accept a visible completion or Esc to dismiss it. Use `BUILD_EXE.bat` to build a Windows executable. See `README_DISTRIBUTION.md` for installer instructions.

 Privacy and limitations  ————————————————————————

The app uses a global keyboard hook while running and processes typing locally when enabled. It keeps a short typing context in memory and stores settings and personal vocabulary locally. It cannot reliably identify password fields: pause it before entering sensitive information. Tab can be intercepted when a completion is available. Moving the caret, switching controls, or using unusual keyboard layouts can cause the tracked prefix to differ from actual text. The overlay is not native inline text. Ranking is heuristic, not a trained generative AI model or a calibrated confidence score. The project is experimental and needs Windows integration testing.



 Live Word Suggestions
 —————————————————————

Real-time word completion designed to improve typing speed and productivity.



https://github.com/user-attachments/assets/a0aa925f-6a03-4703-ad45-ae6e7e00762e




 Settings & Customization
 ————————————————————————

Explore the customizable interface, prediction settings, appearance, personal vocabulary and user profiles.

https://github.com/user-attachments/assets/3d71b844-521e-4e2a-bdf6-788a649c6677

i tap, tab or click to confirm the suggestion
---
