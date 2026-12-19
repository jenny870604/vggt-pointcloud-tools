import unittest

import numpy as np

from rotation import angle, rotation_xy
from run_all import bed, rotation


class AlignmentGeometry(unittest.TestCase):
    def test_up(self):
        for v in ([0, 0, 1], [0, 0, -1], [2, -3, 4]):
            matrix = rotation(v)
            np.testing.assert_allclose(matrix @ (v / np.linalg.norm(v)), [0, 0, 1], atol=1e-9)
            np.testing.assert_allclose(matrix.T @ matrix, np.eye(3), atol=1e-9)
            self.assertAlmostEqual(np.linalg.det(matrix), 1)

    def test_invalid_up(self):
        for v in ([0, 0, 0], [np.nan, 0, 1], [0, np.inf, 0]):
            with self.assertRaises(ValueError):
                rotation(v)

    def test_rotation_order(self):
        x, y, z = np.eye(3)
        np.testing.assert_allclose(rotation_xy(90, 90) @ y, x, atol=1e-9)
        self.assertAlmostEqual(angle(z, -z), 180)
        self.assertAlmostEqual(angle(z, x), 90)

    def test_invalid_angle(self):
        with self.assertRaises(SystemExit):
            rotation_xy(0, np.nan)

    def test_sloped_floor(self):
        x, y = np.indices((20, 20)).reshape(2, -1)
        points = np.column_stack((x, y, 0.1 * x - 2))
        matrix, shift, mask = bed(points, 0.012)
        self.assertTrue(mask.all())
        np.testing.assert_allclose((points @ matrix.T + shift)[:, 2], 0, atol=1e-8)

    def test_no_extent(self):
        with self.assertRaises(ValueError):
            bed(np.zeros((100, 3)), 0.012)
