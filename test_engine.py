import unittest
import numpy as np
from engine import storage, solar


class Checks(unittest.TestCase):
    def test_sun(self):
        # 2 kW x (1 - 20 x .005) x .9
        self.assertAlmostEqual(solar(1000, 25, 2, -.5, 20, .9, 3), 1.62)

    def test_shift(self):
        # charge 1 kWh, deliver .81 DC x .8 AC
        np.testing.assert_allclose(storage([0, 2], [2, 0], 1, 1, .81, 2, .8),
                                   [[0, .648], [1, 0], [.9, 0]], atol=1e-10)
