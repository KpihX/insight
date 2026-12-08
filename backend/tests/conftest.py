"""Test-only environment: in-process store, no secrets, no network."""

from __future__ import annotations

import os

os.environ["INSIGHT_DB_DRIVER"] = "memory"
os.environ["INSIGHT_AUTO_SEED"] = "true"
os.environ.pop("NVIDIA_API_KEY", None)
os.environ.pop("IMAP_HOST", None)
os.environ.pop("SMTP_HOST", None)
