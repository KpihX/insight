"""Test-only environment: in-process store, no secrets, no network."""

from __future__ import annotations

import os

os.environ["SAPIENT_DB_DRIVER"] = "memory"
os.environ["SAPIENT_AUTO_SEED"] = "true"
os.environ.pop("NVIDIA_API_KEY", None)
os.environ.pop("IMAP_HOST", None)
os.environ.pop("SMTP_HOST", None)
