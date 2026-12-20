import unittest
from sum import total


class TestTotals(unittest.TestCase):
    def test_positive(self):
        self.assertEqual(total(4, 3), 7)

    def test_negative(self):
        self.assertEqual(total(-4, 3), -1)


if __name__ == "__main__":
    unittest.main()
