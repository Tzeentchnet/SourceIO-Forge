import numpy as np

from SourceIO.library.utils.math_utilities import linear_to_srgb, srgb_to_linear


def test_srgb_to_linear_leaves_its_input_alone():
    # A float32 array used to be divided by in_range in place.
    color = np.array([255, 128, 0], np.float32)
    linear = srgb_to_linear(color)
    np.testing.assert_array_equal(color, [255, 128, 0])
    np.testing.assert_allclose(linear, [1, 0.215861, 0], atol=1e-5)
    np.testing.assert_allclose(linear_to_srgb(linear), color, atol=1e-3)
