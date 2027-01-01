# AI Agents Chat List Manager

A cross-platform (Only linux version is currently tested) desktop app (Python + Tkinter) that lists, searches, views, exports, and deletes conversation history from multiple AI coding CLI tools in one place:

- **Claude Code** (`~/.claude`)
- **Codex** (`~/.codex`, or `$CODEX_HOME`; JSONL rollout files under `sessions/<YYYY>/<MM>/<DD>/`)
- **Qwen Code** (`~/.qwen`, or `$QWEN_HOME`)
- **codewhale-tui** (`~/.codewhale`, or `$CODEWHALE_HOME`)
- **opencode** (`~/.local/share/opencode`, or `$OPENCODE_DATA`; a SQLite database, not JSON files)
- **Zed** (`~/.local/share/zed/threads/threads.db`, or `--zed-dir`/Settings override; SQLite with zstd-compressed thread JSON — transcripts need `libzstd` or the `zstd` CLI, metadata works without)

Storage locations are auto-detected but fully overridable per tool from the in-app **Settings** dialog.

## Requirements

- Python 3.10+
- `customtkinter` (the only third-party Python package) — `pip install -r requirements.txt`
- Tkinter — bundled with the standard CPython installer on Windows and macOS. On
  minimal Linux installs it may need a separate OS package (not a `pip` package):
  - Debian/Ubuntu: `sudo apt install python3-tk`
  - Arch/Manjaro: `sudo pacman -S tk`
  - Fedora: `sudo dnf install python3-tkinter`

CustomTkinter (and its `darkdetect`/`packaging` dependencies) plus **Pillow**
(for the toolbar icons) are the only non-stdlib dependencies. The **built
binary** (see below) bundles everything into a single self-contained file —
end users install nothing.

## Running from source code

```bash
pip install -r requirements.txt
python3 main.py
```

The UI uses a **Matrix-green theme** in two modes — **dark** (near-black
backgrounds, bright terminal green) and **light** (pale green-white
background, deep green text) — switchable from **Settings → Appearance**.
The choice is persisted in `AppConfig` (`appearance` field).

## Building the binary

```bash
./build.sh
```

This creates a local build venv (`.buildenv/`, gitignored), installs
PyInstaller into it, and produces `dist/agentchatmanager` — a single-file
executable of the Tkinter desktop app. The build needs a working Tkinter in
the system Python (see Requirements above — e.g. `sudo pacman -S tk` on Arch).

**PyInstaller does not cross-compile.** Build on the same OS/architecture you
plan to run the app on. The resulting binary links against the build
machine's glibc, so older-glibc targets need the build done there (or in a
matching container) — same caveat as the CLI sibling.

## Features

- Merged conversation list across all configured tools, with columns for tool,
  project, title, last updated, and message count.
- Search (title/project substring), filter by tool, filter by relative date range,
  sortable columns.
- Read-only transcript viewer with a "show raw JSON" toggle per message.
- Rename a conversation (right-click → Rename... or F2) — writes the title
  where each tool stores it natively: Claude Code's `custom-title` JSONL
  record, Codex's `session_index.jsonl` thread name, Qwen Code's
  `custom_title` record + `.title.json` sidecar, codewhale-tui's
  `metadata.title`, opencode's `session`/`session_v2` `title` column, and
  Zed's `summary` + zstd-compressed thread JSON `title`.
- **Copy to other agent** (right-click context menu) — copies the
  selected conversation into another tool's native storage, preserving the
  title, timestamps and workspace folder so it appears in that agent's own
  `/resume` / sessions list (and in this app). The source conversation is left
  untouched. Supported targets: Claude Code, Codex, Qwen Code, codewhale-tui,
  opencode (v1/v2), Zed. Phase 1 is a textual copy: roles, message order and
  text are preserved; tool calls/thinking markers are carried as plain text.
- Multi-select (`Ctrl`/`Shift` + click): right-click actions (Rename, Copy to
  other agent, Delete, Export) apply to **all selected** rows — Copy uses one
  target for the batch, Export asks for a folder and writes one `.md` per
  conversation, Rename sets the same title on all selected.
- Open a conversation in its owning agent: **double-click** a row to launch
  the matching agent in a new terminal window (in the conversation's
  workspace folder) resuming that session (`claude --resume`, `codex resume`,
  `qwen --resume`, `codewhale resume`, `opencode --session`), or open a Zed
  thread via `zed://agent/thread/<id>`. On Linux it honors `$TERMINAL`, the
  KDE/GNOME/MATE default-terminal settings, `x-terminal-emulator` and a broad
  fallback list (ptyxis, kgx, gnome-terminal, konsole, xfce4-terminal,
  mate-terminal, tilix, terminator, qterminal, lxterminal, alacritty, kitty,
  wezterm, foot, urxvt, st, sakura, terminology, xterm).
- Delete conversations (with confirmation) — select one or several rows
  (`Ctrl`/`Shift` + click) and use the Delete button or context menu; removes
  the underlying file(s).
- Export a conversation to `.md` or `.txt`.
- Settings dialog: view auto-detected storage path per tool, override it with a
  folder picker, or reset to default. Also selects the UI language.

## Adding support for another tool

1. Create `app/adapters/your_tool.py` implementing the `ToolAdapter` interface
   (see `app/adapters/base.py`): `default_base_dir()`, `list_conversations()`,
   `load_conversation()`, `delete_conversation()`.
2. Decorate the class with `@register` (from `app.registry`).

#### Then the adapter is auto-discovered at startup and shows up in the conversation list, filters, and Settings dialog with no else changes.

## Configuration

App settings (language, per-tool path overrides) are stored at:

- Linux: `~/.config/agentchatmanager/config.json` (or `$XDG_CONFIG_HOME`)
- macOS: `~/Library/Application Support/agentchatmanager/config.json`
- Windows: `%APPDATA%\agentchatmanager\config.json`

Logs are written alongside the config file, as `agentchatmanager.log`.

## Testing

```bash
python3 -m unittest discover -s tests -v
```

Tests run only on test files under `tests/fixtures/` (and synthetic SQLite
`opencode.db` / `threads.db` databases built in temp dirs for the opencode and
Zed adapters) — they never touch your real `~/.claude`, `~/.qwen`,
`~/.codewhale`, `~/.codex`, `~/.local/share/opencode`, or `~/.local/share/zed` data.

`tests/test_tree_sync.py` additionally guards the shared `app/` logic against
drift from the CLI sibling's `core/` copy: when `agents-chat-list-manager-cli/`
is checked out next to this repo it asserts the shared source files are
byte-identical and the test suites match apart from the `app.`/`core.` import
prefix (it skips itself in a standalone clone). To fix drift, run
`./sync-shared.sh` from the parent `agents-chat-manager/` directory.

## Internationalization

Only English (`locales/en.json`) ships today. Adding a language is a drop-in file:
copy `locales/en.json` to `locales/xx.json` and translate the values — it appears
automatically in the Settings language picker.

## License

Licensed under the GNU General Public License v3.0 or later
(`GPL-3.0-or-later`). See [LICENSE](LICENSE) for the full license text.
