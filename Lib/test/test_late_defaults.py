import ast
import io
import token
import tokenize
import unittest


class LateDefaultTests(unittest.TestCase):
    def test_mutable_default_is_fresh(self):
        def f(x=>[]):
            x.append(1)
            return x

        first = f()
        second = f()
        self.assertEqual(first, [1])
        self.assertEqual(second, [1])
        self.assertIsNot(first, second)

    def test_explicit_argument_skips_evaluation(self):
        calls = []

        def default():
            calls.append("called")
            return 1

        def f(x=>default()):
            return x

        self.assertEqual(f(42), 42)
        self.assertEqual(calls, [])
        self.assertEqual(f(), 1)
        self.assertEqual(calls, ["called"])

    def test_prior_argument_global_and_closure_lookup(self):
        value = 2

        def f(seq, end=>len(seq), scaled=>end * value):
            return end, scaled

        value = 3
        self.assertEqual(f([1, 2, 3]), (3, 9))

        def outer():
            cell = "initial"

            def inner(x=>cell):
                return x

            cell = "updated"
            return inner

        self.assertEqual(outer()(), "updated")

    def test_mixed_parameter_kinds(self):
        def f(a, b=1, c=>a + b, /, d=>c + 1, *, e=>d + 1, f=9):
            return a, b, c, d, e, f

        self.assertEqual(f(2), (2, 1, 3, 4, 5, 9))
        self.assertEqual(f(2, 10, d=7), (2, 10, 12, 7, 8, 9))
        self.assertEqual(f(2, 10, 20, 30, e=40, f=50), (2, 10, 20, 30, 40, 50))

    def test_late_default_exceptions_propagate(self):
        class Marker(Exception):
            pass

        def boom():
            raise Marker

        def f(x=>boom()):
            return x

        with self.assertRaises(Marker):
            f()

    def test_unbound_self_and_forward_references(self):
        def self_ref(x=>x):
            return x

        with self.assertRaises(UnboundLocalError):
            self_ref()

        def forward_ref(x=>y, y=>1):
            return x, y

        with self.assertRaises(UnboundLocalError):
            forward_ref()
        self.assertEqual(forward_ref(y=5), (5, 5))

    def test_ast_and_unparse(self):
        module = ast.parse("def f(x=>len(seq), *, y=>x): pass")
        func = module.body[0]
        self.assertIsInstance(func.args.defaults[0], ast.LateDefault)
        self.assertIsInstance(func.args.kw_defaults[0], ast.LateDefault)
        self.assertEqual(ast.unparse(module), "def f(x=>len(seq), *, y=>x):\n    pass")

    def test_tokenize_exact_type(self):
        tokens = list(tokenize.generate_tokens(io.StringIO("def f(x=>1): pass").readline))
        self.assertIn(token.EQUALGREATER, [tok.exact_type for tok in tokens])

    def test_rejected_forms(self):
        with self.assertRaises(SyntaxError):
            compile("lambda x=>1: x", "<test>", "eval")

        with self.assertRaisesRegex(SyntaxError, "async functions"):
            exec("async def f(x=>1):\n    return x\n", {})

        with self.assertRaisesRegex(SyntaxError, "generator functions"):
            exec("def f(x=>1):\n    yield x\n", {})


if __name__ == "__main__":
    unittest.main()
