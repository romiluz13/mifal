"""Every route of `flow` refuses every shortcut (flow_walker.py)."""
import unittest

from flow_walker import Walker, walks


class WalkTests(unittest.TestCase):
    def test_every_walk_refuses_every_shortcut(self):
        for name, path in walks():
            with self.subTest(name):
                Walker(self).walk(name, path)


if __name__ == "__main__":
    unittest.main()
