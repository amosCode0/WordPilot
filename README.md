<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:101828,100:6366F1&height=190&section=header&text=WordPilot&fontSize=65&fontColor=FFFFFF&animation=fadeIn&fontAlignY=38&desc=Your%20words.%20One%20step%20ahead.&descAlignY=62&descSize=17" width="100%"/>

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&size=18&duration=3000&pause=1500&color=818CF8&center=true&vCenter=true&width=450&lines=Real-time+word+completion;English+%26+Greek+support;Offline.+Personal.+Customizable." alt="WordPilot"/>

![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?style=flat-square)
![Offline](https://img.shields.io/badge/Mode-Offline-6366F1?style=flat-square)

</div>

## About WordPilot

WordPilot is an experimental offline writing assistant for Windows, built with Python and PySide6. It offers conservative word completion in English and Greek through a small floating overlay.

---

## Features

- Automatic language selection based on the active Windows keyboard layout.
- A single completion suggestion, accepted with Tab; Space remains normal.
- Local dictionary-based ranking and basic context matching.
- Personal vocabulary, profiles, themes and optional Windows startup.

---

## Getting Started

Requires Windows 10/11 and Python 3.12.

1. Extract the source.
2. Run `INSTALL.bat`, then `RUN.bat`.
3. Enable suggestions in Settings.
4. Type a partial word.
5. Press Tab to accept a visible completion or Esc to dismiss it.

Use `BUILD_EXE.bat` to build a Windows executable.

See [README_DISTRIBUTION.md](README_DISTRIBUTION.md) for installer instructions.

---

## Privacy and Limitations

The app uses a global keyboard hook while running and processes typing locally when enabled. It keeps a short typing context in memory and stores settings and personal vocabulary locally.

> [!IMPORTANT]
> WordPilot cannot reliably identify password fields: pause it before entering sensitive information.

Tab can be intercepted when a completion is available. Moving the caret, switching controls, or using unusual keyboard layouts can cause the tracked prefix to differ from actual text.

The overlay is not native inline text. Ranking is heuristic, not a trained generative AI model or a calibrated confidence score.

The project is experimental and needs Windows integration testing.

---

## Live Word Suggestions

Real-time word completion designed to improve typing speed and productivity.

https://github.com/user-attachments/assets/a0aa925f-6a03-4703-ad45-ae6e7e00762e

---

## Settings & Customization

Explore the customizable interface, prediction settings, appearance, personal vocabulary and user profiles.

https://github.com/user-attachments/assets/cffd7aeb-a88c-4f85-95a2-04992a719eb3

Press Tab, or click to confirm suggestions.

---

<div align="center">

**WordPilot — Your words. One step ahead.**

Developed by [amosCode0](https://github.com/amosCode0)

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:101828,100:6366F1&height=90&section=footer" width="100%"/>

</div>
