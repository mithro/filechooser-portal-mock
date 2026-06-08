# The FileChooser portal protocol (and why pydbus)

This document explains how the `org.freedesktop.portal.Desktop` **FileChooser**
flow works, how `filechooser-portal-mock` impersonates it, and the hard-won
findings about D-Bus libraries that make it work reliably in subprocess and CI
contexts. It is the distilled knowledge that justifies this tool's existence.

## What the portal is

Sandboxed and Wayland-aware applications do not draw their own file dialogs.
Instead they call the desktop **portal** over D-Bus, and a separate, trusted
process (`xdg-desktop-portal` plus a backend) shows the dialog and returns the
result. Chromium uses this for the file chooser, including the directory picker
behind **chrome://extensions → "Load unpacked"**.

In a headless or CI environment there is no portal backend, so the call hangs or
times out. This tool provides a portal that answers instantly with a path you
configured.

## The request/response pattern

The FileChooser methods do **not** return the chosen file directly. They follow
the portal's asynchronous request pattern:

1. The application calls
   `FileChooser.OpenFile(s parent_window, s title, a{sv} options)`
   (or `SaveFile`). The `options` dict may contain `handle_token`, `multiple`,
   `directory`, `accept_label`, `filters`, and so on.
2. The method **returns an object path** — a *Request* handle, e.g.
   `/org/freedesktop/portal/desktop/request/<sender>/<token>`.
3. The portal performs the interaction, then emits
   `org.freedesktop.portal.Request.Response(u response, a{sv} results)`
   on that request object. For a successful file selection,
   `results["uris"]` is an array of `file://` URIs.
4. `response` is `0` (success), `1` (user cancelled), or `2` (ended some other
   way).

```text
 app                              portal (this mock)
  │  OpenFile(parent, title, opts)        │
  │ ─────────────────────────────────────►│  create Request object at <handle>
  │  ◄───────────────────────────────────  │  return <handle>
  │  (subscribe to Response on <handle>)   │
  │                                        │  (after a short delay)
  │  ◄─────────  Response(0, {uris:[…]}) ──│  emit signal
```

### The subscription race and the response delay

There is an inherent race: the client must be subscribed to the `Response`
signal before the portal emits it. The real protocol solves this elegantly —
the client passes a `handle_token` in `options` and *predicts* the request path
(`/org/freedesktop/portal/desktop/request/SENDER/TOKEN`, where `SENDER` is the
client's unique bus name with `:` removed and `.` replaced by `_`), subscribing
*before* the call.

This mock takes the simpler, proven route used by the original implementation:
it generates its own handle, returns it, and waits a short
**`response_delay_ms`** (default 100 ms) before emitting `Response`, giving the
client time to subscribe to the returned path. This is what Chrome does and it
works. The delay is therefore **load-bearing, not a hack**.

> **Possible enhancement:** honor `handle_token` to compute the spec-correct
> request path and emit immediately, eliminating the delay-based race for
> clients that pre-subscribe.

## Interfaces this mock serves

| Interface | Members | Notes |
|-----------|---------|-------|
| `org.freedesktop.portal.FileChooser` | `OpenFile`, `SaveFile`, `version` (property) | The core dialog methods. |
| `org.freedesktop.portal.Settings` | `Read`, `ReadAll` | Minimal. Chrome probes `org.freedesktop.appearance` `color-scheme` during its portal-availability check; without an answer the probe can stall. |
| `org.freedesktop.portal.Request` | `Close`, `Response` (signal) | One object per request; carries the result. |

## Why pydbus and not dbus-python

The original implementation first used **dbus-python** and hit a subtle,
maddening failure: D-Bus services registered, method handlers *ran*, but their
return values never reached the caller — every call ended in
`org.freedesktop.DBus.Error.NoReply` after a timeout. Chrome would log
*"Portal availability checked before test was complete"* and no dialog appeared.

The root cause is dbus-python's GLib main-loop integration in **subprocess /
I/O-redirected / threaded** contexts: replies are not delivered from the main
loop back over the bus. Attempts that did **not** fix it:

- moving `DBusGMainLoop` init before stdout redirection,
- `GLib.threads_init()`,
- running the loop in a background thread,
- longer waits,
- skipping introspection.

**Switching to pydbus fixed it completely.** pydbus has proper
`GLib.MainLoop` integration; method replies and signals are delivered
reliably. With pydbus, Chrome detects the portal, queries its capabilities,
calls `OpenFile`, receives the `Response`, and loads the extension.

| Behavior | dbus-python | pydbus |
|----------|:-----------:|:------:|
| Service registration | ✓ | ✓ |
| Method handlers run | ✓ | ✓ |
| **Method replies delivered** | ✗ `NoReply` | ✓ |
| Signal emission | awkward | simple |
| Works in a subprocess | ✗ | ✓ |

This is why `filechooser-portal-mock` depends on pydbus, and why it runs the
portal as a **subprocess** (the proven configuration) even from the Python API.

## pydbus implementation notes

A few non-obvious requirements, learned the hard way:

- **Declare the signal as a class attribute.** pydbus wires a signal from a
  class attribute created with `pydbus.generic.signal()`:

  ```python
  from pydbus.generic import signal
  class _Request:
      Response = signal()
      def emit(self):
          self.Response(code, results)   # emits the D-Bus signal
  ```

- **Register request objects under their own paths** with
  `bus.register_object(path, obj, None)` rather than another `publish()`.
- **Keep references to Request objects.** They must not be garbage-collected
  before their delayed `Response` fires; the portal holds them in a list.
- **Emit the result after a delay** with `GLib.timeout_add(delay_ms, emit)`.
- **Log to stderr / a file**, not stdout. When a parent pipes the subprocess's
  stdout and does not drain it, `print()` output is lost; this tool keeps stdout
  for the readiness handshake and sends logs to stderr.

## pydbus is stable but unmaintained

pydbus has not seen a release in years. It is small, pure-Python, and continues
to work against current PyGObject (verified against gi 3.56). We keep it because
it is the proven solution. If it ever breaks against a future GLib, the
migration path is to re-implement the same flow directly on
`gi.repository.Gio` (GDBus) — more verbose, but fully maintained. The interface
XML and request/response logic in this tool would carry over directly.

## References

- xdg-desktop-portal FileChooser:
  <https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.FileChooser.html>
- The Request pattern:
  <https://flatpak.github.io/xdg-desktop-portal/docs/doc-org.freedesktop.portal.Request.html>
