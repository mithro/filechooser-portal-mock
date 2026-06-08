#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Example: load an unpacked Chrome extension in an automated Selenium test.

This is the flagship use case. It:

  1. starts the mock portal on a private bus (via ``serve``),
  2. launches Chrome (under an existing X display, e.g. Xvfb) on that bus,
  3. opens chrome://extensions, enables developer mode, clicks "Load unpacked",
  4. lets the portal answer the directory chooser with the extension path,
  5. verifies the extension was loaded.

Requirements (install separately): a Chrome/Chromium + chromedriver, Selenium
(`pip install "filechooser-portal-mock[examples]"`), and a display. For
headless CI, start Xvfb first, e.g.:

    Xvfb :99 -screen 0 1920x1080x24 &
    DISPLAY=:99 python examples/selenium_load_unpacked.py /abs/path/to/extension

Run with no arguments to use a tiny throwaway extension created in a temp dir.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

from filechooser_portal import serve


def _make_demo_extension(directory: Path) -> Path:
    """Write a minimal Manifest V3 extension into *directory*."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "manifest.json").write_text(
        '{\n'
        '  "manifest_version": 3,\n'
        '  "name": "filechooser-portal-mock demo",\n'
        '  "version": "1.0",\n'
        '  "background": {"service_worker": "background.js"}\n'
        '}\n'
    )
    (directory / "background.js").write_text(
        'console.log("demo extension loaded");\n'
    )
    return directory


def _enable_developer_mode(driver):
    driver.execute_script(
        """
        const mgr = document.querySelector('extensions-manager');
        const toolbar = mgr.shadowRoot.querySelector('extensions-toolbar');
        const toggle = toolbar.shadowRoot.querySelector('#devMode');
        if (!toggle.checked) toggle.click();
        """
    )


def _click_load_unpacked(driver):
    driver.execute_script(
        """
        const mgr = document.querySelector('extensions-manager');
        const toolbar = mgr.shadowRoot.querySelector('extensions-toolbar');
        toolbar.shadowRoot.querySelector('#loadUnpacked').click();
        """
    )


def _loaded_extension_names(driver):
    return driver.execute_script(
        """
        const mgr = document.querySelector('extensions-manager');
        return [...mgr.shadowRoot.querySelectorAll('extensions-item')]
            .map(item => item.shadowRoot.querySelector('#name').textContent.trim());
        """
    )


def run(extension_path: str) -> int:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    # Start the portal; it answers the "Load unpacked" directory chooser.
    with serve(extension_path) as portal:
        # Chrome must share the portal's private bus.
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = portal.bus_address

        options = Options()
        options.add_argument("--ozone-platform=x11")  # use the X display, not headless
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        driver = webdriver.Chrome(options=options)
        try:
            driver.get("chrome://extensions")
            time.sleep(1)
            _enable_developer_mode(driver)
            time.sleep(1)

            _click_load_unpacked(driver)
            time.sleep(2)  # allow the portal round-trip + extension load

            names = _loaded_extension_names(driver)
            print("Loaded extensions:", names)
            ok = any("filechooser-portal-mock demo" in n for n in names)
            print("SUCCESS" if ok else "FAILED: extension not found")
            return 0 if ok else 1
        finally:
            driver.quit()


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv:
        return run(argv[0])
    with tempfile.TemporaryDirectory() as tmp:
        ext = _make_demo_extension(Path(tmp) / "demo_extension")
        return run(str(ext))


if __name__ == "__main__":
    raise SystemExit(main())
