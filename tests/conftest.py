import pandas as pd
import pytest

from config import PROVINCE
from data import Population


@pytest.fixture
def sample():
    frame = pd.DataFrame({
        PROVINCE: [400, 440, 470],
        "A": [100, 120, 150],
        "B": [200, 190, 180],
        "C": [None, 10, 10],
        "D": [100, 120, 130],
        "E": [0, 0, 0],
    }, index=[2022, 2023, 2024], dtype="Int64")
    return Population(frame, {"D": {2023}})
