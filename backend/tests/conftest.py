"""Keep the test suite independent of the local demo database and API keys."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_temp = TemporaryDirectory(prefix="leakguard-tests-")
root = Path(_temp.name)
os.environ.update(
    DATABASE_URL=f"sqlite:///{root / 'test.db'}",
    UPLOAD_DIR=str(root / "uploads"),
    SAMPLE_DOCS_DIR=str(root / "samples"),
    GEMINI_API_KEY="",
    FUTURE_AGI_ENABLED="false",
    TRAJECTDB_URL="", TRAJECTDB_API_KEY="",
    FI_API_KEY="",
    FI_SECRET_KEY="",
)
