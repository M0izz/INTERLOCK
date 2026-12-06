"""Engine test fixtures. Factories live in factories.py (tests/engine is on the pytest pythonpath)."""

import pytest

from factories import golden_model, make_edge, make_event, make_node, make_repair


@pytest.fixture
def node():
    return make_node


@pytest.fixture
def edge():
    return make_edge


@pytest.fixture
def golden():
    return golden_model()



@pytest.fixture
def event():
    return make_event


@pytest.fixture
def repair():
    return make_repair
