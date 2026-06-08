# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions use a
two-part `MAJOR.MINOR` scheme, matching the project's `vXX.ZZZ` git tags.

## [Unreleased]
### Changed
- Versioning is now derived from git via hatch-vcs (`git describe`). Every push
  to `main` is published to PyPI as a post-release (e.g. `0.1.post3`); `vX.Y`
  tags publish clean releases.

## [0.1] - 2026-06-08
### Added
- Initial release: a mock `org.freedesktop.portal.Desktop` **FileChooser**
  service that answers native file dialogs with a preset path, for headless/CI
  GUI and browser tests.
- `FileChooserPortal` service object: `OpenFile` / `SaveFile`, a `version`
  property, and a minimal `Settings` interface; subclass hooks
  `on_open_file` / `on_save_file` for dynamic behavior.
- `Response` value type with `select()`, `cancel()`, and `error()` helpers.
- `run_portal()`, the `serve()` context manager, and `isolated_dbus_session()`.
- `filechooser-portal` CLI and `python -m filechooser_portal` entry point, with
  a machine-readable readiness handshake (`--ready-fd` / stdout sentinel).
- `file_chooser_portal` pytest fixture (auto-registered plugin).
- Documentation of the portal protocol and the pydbus-vs-dbus-python findings.

[Unreleased]: https://github.com/mithro/filechooser-portal-mock/compare/v0.1...HEAD
[0.1]: https://github.com/mithro/filechooser-portal-mock/releases/tag/v0.1
