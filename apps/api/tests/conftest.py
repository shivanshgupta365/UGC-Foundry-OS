import os
import tempfile
from pathlib import Path

import pytest

test_root = Path(tempfile.mkdtemp(prefix="ugc-foundry-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{test_root / 'test.db'}"
os.environ["DATA_ROOT"] = str(test_root / "data")
os.environ["PROVIDER_MODE"] = "MOCK"
os.environ["INLINE_JOBS"] = "true"

from fastapi.testclient import TestClient  # noqa: E402

from ugc_foundry.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client
