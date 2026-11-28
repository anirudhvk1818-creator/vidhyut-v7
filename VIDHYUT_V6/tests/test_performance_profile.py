import unittest

from core.performance import (
    is_low_power,
    ANIMATION_INTERVAL_MS,
    CYBER_INTERVAL_MS,
    GALAXY_POINT_COUNT,
    ATTRACTOR_TRAIL_LENGTH,
)


class PerformanceProfileTests(unittest.TestCase):
    def test_dual_core_pc_uses_lite_mode_even_if_ram_detection_missing(self):
        self.assertTrue(is_low_power(2, None))

    def test_four_gb_pc_uses_lite_mode(self):
        self.assertTrue(is_low_power(4, 4.0))

    def test_modern_pc_does_not_use_lite_mode(self):
        self.assertFalse(is_low_power(8, 16.0))

    def test_lite_profile_reduces_rendering_work(self):
        self.assertGreaterEqual(ANIMATION_INTERVAL_MS, 80)
        self.assertGreaterEqual(CYBER_INTERVAL_MS, 100)
        self.assertLess(GALAXY_POINT_COUNT, 9500)
        self.assertLess(ATTRACTOR_TRAIL_LENGTH, 950)


if __name__ == "__main__":
    unittest.main()
