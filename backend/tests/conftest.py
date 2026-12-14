import os
import shutil
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="job-agents-test-"))
shutil.copytree(Path(__file__).resolve().parent.parent / "data" / "profile", _tmp / "profile")
os.environ.update(
    {
        "LLM_PROVIDER": "fake",
        "EMBEDDINGS_PROVIDER": "hash",
        "PROFILE_DIR": str(_tmp / "profile"),
        "CHROMA_DIR": str(_tmp / "chroma"),
        "DATABASE_PATH": str(_tmp / "apps.db"),
    }
)

import pytest  # noqa: E402

from app.rag.profile_store import ingest_profile  # noqa: E402

JOBS = Path(__file__).resolve().parent.parent / "data" / "jobs"


@pytest.fixture(scope="session", autouse=True)
def indexed():
    return ingest_profile(reset=True)


@pytest.fixture
def jd():
    return lambda name: (JOBS / f"{name}.md").read_text(encoding="utf-8")
