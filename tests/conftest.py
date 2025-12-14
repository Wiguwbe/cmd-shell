import pytest
from types import SimpleNamespace

@pytest.fixture
def resources(resource_path):

    input_file = f"{resource_path}.in"
    expect_file = f"{resource_path}.out"

    return SimpleNamespace(
            input=input_file,
            expect=expect_file,
    )

