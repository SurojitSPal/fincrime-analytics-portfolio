"""The dashboard tests look at the dashboard details, so they go past the data check (it has its own tests)."""
import os

os.environ.setdefault("ARGUS_SKIP_DATA_CHECK", "1")
