# Design: filechooser-portal-mock

**Date:** 2026-06-08
**Status:** Implemented (v0.1.0)

This records the design agreed during brainstorming, before implementation. It
is the "why" behind the structure; see `docs/protocol.md` for protocol details.

## Origin

The tool was extracted from a single 277-line script
(`dbus_complete_portal_pydbus.py`) in the `youtube-shortcuts` project, where it
existed solely to load an unpacked Chrome extension during automated Selenium
tests. The goal of this project is to turn that proven script into a proper,
reusable tool that multiple Chrome-extension codebases (and anything else that
drives a native file dialog) can depend on.

## Purpose and scope

A focused **file-dialog automation** utility: a mock of the
`org.freedesktop.portal.Desktop` FileChooser interface that answers native
file open/save dialogs with a preset result, for headless/CI GUI and browser
tests. The flagship use case is loading unpacked Chrome extensions; open/save
dialogs in any portal-using app are also supported. It is intentionally **not**
a general-purpose portal mock (no Screenshot, Notification, etc.).

## Key decisions

1. **Language: Python.** The proven implementation is Python on pydbus + GLib;
   re-implementing elsewhere would discard hard-won correctness.

2. **Distribution: a pip package exposing both a CLI and a library.**
   - A **language-agnostic CLI** (`filechooser-portal`, plus
     `python -m filechooser_portal`) is the primary contract, so JS/Playwright,
     shell, and other non-Python harnesses can use it via subprocess.
   - A **Python API** (context manager + pytest fixture) layers convenience on
     top for Python consumers.

3. **Response model: static by default, dynamic via subclassing.**
   - The CLI sets one static answer (path(s), `--cancel`, or `--error`).
   - For dynamic behavior, users subclass `FileChooserPortal` (override
     `on_open_file`/`on_save_file`) or pass a callable answer — "write your own
     Python." No bespoke IPC control channel (YAGNI).

4. **Run as a subprocess, even from Python.** The original dbus-python failures
   were in threaded/subprocess contexts; the proven-safe configuration is a
   dedicated subprocess running a pydbus `GLib.MainLoop`. The pytest fixture and
   `serve()` therefore launch a subprocess rather than threading a loop into the
   test process.

5. **Own the isolated bus.** You cannot claim
   `org.freedesktop.portal.Desktop` on a real session bus, so the tool ships an
   `isolated_dbus_session()` helper and `serve()` starts a private
   `dbus-daemon` automatically.

6. **Condition-based readiness.** Instead of the original `time.sleep(2)` after
   launching the portal, the portal signals readiness (stdout sentinel +
   optional `--ready-fd`) only once it actually owns the bus name; consumers
   wait on that signal.

## Architecture

Modules are layered by import weight so the desktop stack is only pulled in
where it is genuinely needed:

| Module | Imports GLib/pydbus? | Responsibility |
|--------|:--------------------:|----------------|
| `constants.py` | no | Names, paths, defaults, sentinels. |
| `responses.py` | no | `Response` value type + URI helpers. |
| `session.py` | no | Start/stop a private `dbus-daemon`. |
| `runner.py` | only inside `run_portal` | `run_portal`, `serve`, `Portal`. |
| `cli.py` | deferred to `main` body | Argument parsing + wiring. |
| `pytest_plugin.py` | no | `file_chooser_portal` fixture. |
| `portal.py` | **yes** | The pydbus service object. |

`__init__.py` exposes the public API and imports `FileChooserPortal` lazily via
`__getattr__`, so `import filechooser_portal`, the CLI's `--help`, and the
`serve`/fixture paths never import GLib in the consumer's own process — it lives
only in the portal subprocess.

## Data flow

```
serve("/path") / fixture / CLI
   └─ isolated_dbus_session()  ──►  private dbus-daemon (address)
   └─ subprocess: python -m filechooser_portal /path   (DBUS_SESSION_BUS_ADDRESS=address)
        └─ run_portal(FileChooserPortal(answer))
             ├─ publish org.freedesktop.portal.Desktop
             ├─ on name owned -> print READY sentinel
             └─ OpenFile/SaveFile -> register Request -> emit Response(after delay)
   app under test (same DBUS_SESSION_BUS_ADDRESS) receives the configured path
```

## Testing strategy

- **Unit:** the pure `Response` type and CLI argument handling.
- **Integration (the key test):** the test process acts as the portal's D-Bus
  *client* over a private bus — calls `OpenFile`/`SaveFile`, subscribes to
  `Response`, and asserts the URIs/codes. No X display, no browser, fully
  deterministic.
- **End-to-end (example, not gating):** a Selenium + Xvfb + Chrome script lives
  in `examples/`, skipped/manual because it is heavy and environment-dependent.

## Out of scope (for now)

- Other portal interfaces (Screenshot, Notification, etc.).
- A runtime IPC control channel for the CLI (dynamic behavior is the library's
  job).
- Non-Linux platforms.
- `handle_token`-based request paths (documented as a future enhancement).
