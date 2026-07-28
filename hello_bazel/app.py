from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from hello_bazel import CommonConfiguration, native_add


def make_message(config: CommonConfiguration) -> str:
    """Build the CLI message using both Python and the native extension."""
    values: NDArray[np.float64] = np.asarray([20.0, 22.0], dtype=np.float64)
    answer = native_add(float(values[0]), float(values[1]))
    return f"Hello, {config.who_am_i}. Native answer: {answer:g}"
