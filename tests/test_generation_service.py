import unittest

from beidou_grid.application.generation_service import GenerationService
from beidou_grid.domain.errors import ConfigurationError


class FakeConfig:
    def __init__(self, errors=None):
        self.errors = errors or []

    def validate(self):
        return self.errors


class GenerationServiceTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def generator(name):
            def run(config, progress_callback=None, stop_event=None):
                self.calls.append((name, config, progress_callback, stop_event))
                return {name: True}
            return run

        self.service = GenerationService(generator("2d"), generator("3d"))

    def test_dispatches_2d(self):
        config = FakeConfig()
        self.assertEqual(self.service.execute("2d", config), {"2d": True})
        self.assertEqual(self.calls[0][0], "2d")

    def test_dispatches_3d(self):
        config = FakeConfig()
        self.assertEqual(self.service.execute("3d", config), {"3d": True})
        self.assertEqual(self.calls[0][0], "3d")

    def test_rejects_invalid_config_before_running_algorithm(self):
        with self.assertRaises(ConfigurationError):
            self.service.execute("2d", FakeConfig(["范围无效"]))
        self.assertEqual(self.calls, [])

    def test_rejects_unknown_generation_type(self):
        with self.assertRaises(ValueError):
            self.service.execute("4d", FakeConfig())


if __name__ == "__main__":
    unittest.main()
