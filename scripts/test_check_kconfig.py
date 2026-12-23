"""Run with: python -m unittest discover scripts"""
import tempfile
import unittest
from pathlib import Path

import check_kconfig as ck

# Built from parts, so the checker does not flag its own tests.
C = "CONFIG" + "_"
KNOWN = {"ASSERT", "GPIO", "GPIO_EMUL"}


class CheckKconfig(unittest.TestCase):
    def names(self, text, suffix=".conf"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / f"file{suffix}"
            path.write_text(text, encoding="utf-8")
            return [(number, name) for _, number, name in ck.unknown_names([path], KNOWN)]

    def test_unknown_name_in_a_comment(self):
        self.assertEqual(self.names(f"{C}ASSERT=y\n# hidden by {C}NDEBUG\n"), [(2, "NDEBUG")])

    def test_unknown_name_in_c(self):
        self.assertEqual(self.names(f"if (IS_ENABLED({C}GPOI)) {{\n", ".c"), [(1, "GPOI")])

    def test_known_generated_and_wildcard_names(self):
        self.assertEqual(self.names(f"{C}GPIO=y {C}DT_HAS_GPIO_LEDS_ENABLED {C}GPIO_*\n"), [])

    def test_wildcard_that_matches_nothing(self):
        self.assertEqual(self.names(f"{C}NOPE_*\n"), [(1, "NOPE_")])

    def test_sysbuild_names_are_left_alone(self):
        self.assertEqual(self.names(f"SB_{C}BOOTLOADER_MCUBOOT=y\n"), [])

    def test_parse_reads_config_and_menuconfig(self):
        listing = "./zephyr/a/Kconfig:3:config ASSERT\n./zephyr/b/Kconfig:9:menuconfig GPIO\n./x/Kconfig:1:config A if B\n"
        self.assertEqual(ck.parse(listing), {"ASSERT": ["zephyr/a/Kconfig:3"], "GPIO": ["zephyr/b/Kconfig:9"]})

    def test_parse_skips_zephyr_samples_and_tests(self):
        listing = "./zephyr/samples/a/Kconfig:1:config DEMO\n./zephyr/tests/b/Kconfig:1:config PROBE\n"
        self.assertEqual(ck.parse(listing), {})


if __name__ == "__main__":
    unittest.main()
