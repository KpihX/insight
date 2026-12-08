"""Single source of truth for the package version."""

from __future__ import annotations

import importlib.metadata

_DIST_NAME = "insight-api"


def get_version() -> str:
    try:
        return importlib.metadata.version(_DIST_NAME)
    except importlib.metadata.PackageNotFoundError:
        return "0+unknown"
