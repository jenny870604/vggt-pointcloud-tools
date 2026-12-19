import unittest

import numpy as np

from rotation import angle, rotation_xy
from alignment_geometry import fit_support_plane, gravity_rotation


class AlignmentGeometry(unittest.TestCase):
    def test_up(self):
        for v in ([0, 0, 1], [0, 0, -1], [2, -3, 4]):
            matrix = gravity_rotation(v)
            np.testing.assert_allclose(matrix @ (v / np.linalg.norm(v)), [0, 0, 1], atol=1e-9)
            np.testing.assert_allclose(matrix.T @ matrix, np.eye(3), atol=1e-9)
            self.assertAlmostEqual(np.linalg.det(matrix), 1)

    def test_invalid_up(self):
        for v in ([0, 0, 0], [np.nan, 0, 1], [0, np.inf, 0]):
            with self.assertRaises(ValueError):
                gravity_rotation(v)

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
        matrix, shift, mask = fit_support_plane(points, 0.012)
        self.assertTrue(mask.all())
        np.testing.assert_allclose((points @ matrix.T + shift)[:, 2], 0, atol=1e-8)

    def test_no_extent(self):
        with self.assertRaises(ValueError):
            fit_support_plane(np.zeros((100, 3)), 0.012)

    def test_pair_and_selection(self):
        from alignment_geometry import compare

        x, y = np.indices((20, 20)).reshape(2, -1)
        cloud = np.column_stack((x, y, .1*x + .01*np.sin(y)))
        for limit, expected in [(5, "B"), (10, "D")]:
            runs = compare(cloud, [0, 0, 1], .012, limit, np.eye(3))
            self.assertEqual(list(runs), ["A", "B", "C0", "C", "D0", "D", "E"])
            for i in (0, 1):
                np.testing.assert_allclose(runs["E"][i], runs[expected][i])
            self.assertFalse(np.allclose(runs["C0"][0], runs["C"][0]))
            np.testing.assert_allclose(runs["D0"][0], runs["C0"][0])
            np.testing.assert_allclose(runs["D"][0], runs["C"][0])

    def test_failed_plane_preserves_gravity(self):
        from alignment_geometry import compare

        runs = compare(np.zeros((60, 3)), [0, -1, 0], .012, 5)
        self.assertIsNone(runs["D"][0])
        np.testing.assert_allclose(runs["E"][0], runs["B"][0])

    def test_camera_and_remapped_frames(self):
        from alignment_geometry import CAMERA

        for up in ([1, -2, 3], [0, 0, 1], [0, 0, -1]):
            remapped = gravity_rotation(CAMERA @ up, np.eye(3))
            np.testing.assert_allclose(remapped @ CAMERA, gravity_rotation(up), atol=1e-10)
