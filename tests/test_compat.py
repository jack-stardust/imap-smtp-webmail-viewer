import asyncio
import unittest

from mailtool.compat import run_blocking


class CompatTests(unittest.TestCase):
    def test_run_blocking_uses_executor_fallback(self):
        async def main():
            return await run_blocking(lambda value: value + 1, 41)

        self.assertEqual(asyncio.run(main()), 42)


if __name__ == "__main__":
    unittest.main()
