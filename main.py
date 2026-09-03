#!/usr/bin/env python3
"""
MKV Track Changer - A tool to set default audio and subtitle tracks in MKV files.

This is the main entry point for the application.
"""

import os
import sys

import webview


def get_base_path():
    """Get the base path for resources."""
    if getattr(sys, "frozen", False):
        # Running as compiled executable
        return sys._MEIPASS
    else:
        # Running as script
        return os.path.dirname(__file__)


def get_ui_path():
    """Get the path to the UI directory."""
    return os.path.join(get_base_path(), "ui", "index.html")


def main():
    """Main entry point for the application."""
    # Add src directory to path for imports
    base_path = get_base_path()
    src_path = os.path.join(base_path, "src")
    if src_path not in sys.path:
        sys.path.insert(0, src_path)

    # Now import API after path is set up
    from api import API

    api = API()

    # Check if mkvmerge is available
    check_result = api.check_mkvtoolnix()
    if not check_result.get("installed"):
        print(f"Warning: {check_result.get('error', 'MKVToolNix not found')}")
        # We'll show this error in the UI instead of failing here

    ui_path = get_ui_path()

    # Create the window
    window = webview.create_window(
        title="MKV Default Track Switcher",
        url=ui_path,
        js_api=api,
        width=900,
        height=700,
        min_size=(700, 500),
        background_color="#1a1a2e",
        maximized=True,
    )

    # Store window reference in API for dialogs
    api.set_window(window)
    window.events.loaded += api.register_drop_handler

    # Start the application
    webview.start(debug=False)


if __name__ == "__main__":
    main()
