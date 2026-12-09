#!/usr/bin/env python3
"""iTerm AutoLaunch entry point: runs the Claude panel from the folder this file really lives in (symlink it into
AutoLaunch); the panel reloads itself when its source or config changes."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

import iterm2  # noqa: E402
import claude_sidebar  # noqa: E402

iterm2.run_forever(claude_sidebar.main)
