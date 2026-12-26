import pytest

from vox.extraction import make_extractor
from vox.service import VisitService
from vox.storage import Database


@pytest.fixture
def db():
    database = Database("sqlite:///:memory:")
    database.initialize()
    database.seed()
    yield database
    database.engine.dispose()


@pytest.fixture
def service(db):
    return VisitService(db, make_extractor())
