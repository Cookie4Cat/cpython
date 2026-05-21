import unittest
import ast


class LateBoundDefaultsTest(unittest.TestCase):

    def namespace_from(self, source):
        ns = {}
        exec(source, ns)
        return ns

    def test_basic_mutable_default_is_late_bound(self):
        ns = self.namespace_from(
            "def add(x, items=>[]):\n"
            "    items.append(x)\n"
            "    return items\n"
        )

        add = ns["add"]
        a = add(1)
        b = add(2)

        self.assertEqual(a, [1])
        self.assertEqual(b, [2])
        self.assertIsNot(a, b)

    def test_late_default_can_see_prior_argument(self):
        ns = self.namespace_from(
            "def f(a, b=>a + 1):\n"
            "    return b\n"
        )

        f = ns["f"]
        self.assertEqual(f(4), 5)
        self.assertEqual(f(4, 10), 10)

    def test_late_defaults_run_left_to_right(self):
        ns = self.namespace_from(
            "def f(a=>1, b=>a + 1):\n"
            "    return a, b\n"
        )

        self.assertEqual(ns["f"](), (1, 2))

    def test_unparse_preserves_late_default_marker(self):
        tree = ast.parse(
            "def f(a, b=>a + 1):\n"
            "    return b\n"
        )

        self.assertIn("b=>a + 1", ast.unparse(tree))

    def test_lambda_is_not_supported(self):
        with self.assertRaises(SyntaxError):
            compile("lambda x=>1: x", "<test>", "eval")

    def test_async_function_is_not_supported(self):
        with self.assertRaisesRegex(SyntaxError, "async functions"):
            compile(
                "async def f(x=>1):\n"
                "    return x\n",
                "<test>",
                "exec",
            )

    def test_generator_function_is_not_supported(self):
        with self.assertRaisesRegex(SyntaxError, "generator functions"):
            compile(
                "def f(x=>1):\n"
                "    yield x\n",
                "<test>",
                "exec",
            )

    def test_keyword_only_late_default_is_not_supported(self):
        with self.assertRaises(SyntaxError):
            compile(
                "def f(*, x=>1):\n"
                "    return x\n",
                "<test>",
                "exec",
            )


if __name__ == "__main__":
    unittest.main()
