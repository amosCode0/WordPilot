# WordPilot 3.0 — Windows release workflow

## Deliverables

- `dist\\WordPilot.exe`: one-file Windows desktop executable, bundles Python and dependencies.
- `installer_output\\WordPilot_Setup_3.0.0.exe`: optional per-user Windows installer created with Inno Setup 6.

End users only need the Setup EXE (recommended) or the standalone WordPilot EXE. They do not need Python, pip, source files or a terminal.

## Build on Windows

1. Use 64-bit Windows 10/11 and Python 3.12.
2. Extract the source archive to a normal local folder.
3. Run `INSTALL.bat` once.
4. Run `BUILD_EXE.bat` and wait for `BUILD SUCCESSFUL`.
5. Test `dist\\WordPilot.exe` from a standard Windows account.
6. Optional: install Inno Setup 6, open `WordPilot_Setup.iss` and compile it.
7. Test the resulting setup and uninstall on a clean Windows user account or PC without Python.

Build on Windows: a PyInstaller executable is specific to the operating system on which it is built.

## Startup behavior

The app always supports manual launch from the desktop/Start Menu shortcut. On its Startup page, the user may also enable automatic launch at sign-in. An optional second checkbox controls whether that automatic launch opens the main window or starts minimized in the system tray. The setting is stored under the current Windows user's `HKCU` Run key; no administrator rights are needed.
