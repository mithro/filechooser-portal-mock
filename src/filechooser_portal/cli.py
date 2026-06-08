# SPDX-License-Identifier: Apache-2.0
"""Command-line entry point: the ``filechooser-portal`` console script."""
from __future__ import annotations

import argparse
import contextlib
import logging
import os
import sys

from . import __version__
from .constants import (
    BUS_ADDRESS_PREFIX,
    DEFAULT_RESPONSE_DELAY_MS,
    DEFAULT_VERSION,
    READY_SENTINEL,
)
from .responses import Response

log = logging.getLogger("filechooser_portal")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="filechooser-portal",
        description=(
            "Mock xdg-desktop-portal FileChooser service: answer native file "
            "dialogs with a preset path for headless/CI testing."
        ),
        epilog=(
            "examples:\n"
            "  filechooser-portal /abs/path/to/extension\n"
            "  filechooser-portal --isolated-bus /abs/path/to/dir\n"
            "  filechooser-portal --cancel\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "paths", nargs="*", metavar="PATH",
        help="path(s) returned as the selection (success response)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--cancel", action="store_true",
        help="respond as though the user cancelled the dialog",
    )
    mode.add_argument(
        "--error", action="store_true",
        help="respond as though the request failed",
    )
    busgrp = parser.add_mutually_exclusive_group()
    busgrp.add_argument(
        "--bus", metavar="ADDRESS",
        help="D-Bus session address to publish on "
             "(default: $DBUS_SESSION_BUS_ADDRESS)",
    )
    busgrp.add_argument(
        "--isolated-bus", action="store_true",
        help="start a private dbus-daemon and print its address to stdout",
    )
    parser.add_argument(
        "--portal-version", type=int, default=DEFAULT_VERSION, metavar="N",
        help=f"FileChooser version to advertise (default {DEFAULT_VERSION})",
    )
    parser.add_argument(
        "--response-delay-ms", type=int, default=DEFAULT_RESPONSE_DELAY_MS,
        metavar="MS",
        help="delay before emitting the Response signal "
             f"(default {DEFAULT_RESPONSE_DELAY_MS})",
    )
    parser.add_argument(
        "--ready-fd", type=int, metavar="FD",
        help="write a line to this file descriptor once the portal is ready",
    )
    parser.add_argument("--log", metavar="FILE", help="also write logs to FILE")
    parser.add_argument(
        "-v", "--verbose", action="count", default=0,
        help="-v for info, -vv for debug logging",
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true",
        help="log only warnings and errors",
    )
    parser.add_argument(
        "-V", "--version", action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _configure_logging(args):
    if args.quiet:
        level = logging.ERROR
    elif args.verbose >= 2:
        level = logging.DEBUG
    elif args.verbose == 1:
        level = logging.INFO
    else:
        level = logging.WARNING
    logger = logging.getLogger("filechooser_portal")
    logger.setLevel(level)
    logger.propagate = False
    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(
        logging.Formatter("[filechooser-portal] %(levelname)s: %(message)s")
    )
    logger.addHandler(stream)
    if args.log:
        fileh = logging.FileHandler(args.log)
        fileh.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(message)s")
        )
        logger.addHandler(fileh)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args)

    if sum([bool(args.paths), args.cancel, args.error]) != 1:
        parser.error("provide one or more PATH arguments, or --cancel / --error")

    if args.cancel:
        answer = Response.cancel()
    elif args.error:
        answer = Response.error()
    else:
        for path in args.paths:
            if not os.path.exists(path):
                log.warning("path does not exist (returning it anyway): %s", path)
        answer = Response.select(*args.paths)

    if (not args.isolated_bus and not args.bus
            and not os.environ.get("DBUS_SESSION_BUS_ADDRESS")):
        parser.error(
            "no D-Bus session: use --isolated-bus, --bus ADDRESS, or set "
            "DBUS_SESSION_BUS_ADDRESS"
        )

    # Defer the heavy imports so --help / --version work without GLib present.
    from .portal import FileChooserPortal
    from .runner import run_portal
    from .session import isolated_dbus_session

    portal = FileChooserPortal(
        answer,
        version=args.portal_version,
        response_delay_ms=args.response_delay_ms,
    )

    def on_ready():
        if args.ready_fd is not None:
            try:
                os.write(args.ready_fd, b"READY\n")
                os.close(args.ready_fd)
            except OSError:
                log.warning("failed to signal readiness on fd %d",
                            args.ready_fd, exc_info=True)
        print(READY_SENTINEL, flush=True)

    with contextlib.ExitStack() as stack:
        bus_address = args.bus
        if args.isolated_bus:
            bus_address = stack.enter_context(isolated_dbus_session())
            print(f"{BUS_ADDRESS_PREFIX}{bus_address}", flush=True)
        return run_portal(portal, bus_address=bus_address, on_ready=on_ready)
