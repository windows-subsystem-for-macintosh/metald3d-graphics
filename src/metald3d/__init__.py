# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental offline AIR to Direct3D 12 translator."""

from .container import Library, Refusal
from .lower import translate

__all__ = ["Library", "Refusal", "translate"]
