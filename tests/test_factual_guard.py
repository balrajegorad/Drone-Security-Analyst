import ast
import unittest
from pathlib import Path


class FactualGuardTests(unittest.TestCase):
    def test_guard_and_polish(self):
        tree = ast.parse((Path(__file__).resolve().parents[1] / "app/agent/graph.py").read_text())
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {"is_faithful", "polish"}]
        ns = {"AgentState": dict}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "graph.py", "exec"), ns)
        draft = "Two tracked people; three alerts at 00:00, 00:01, 02:10."
        self.assertFalse(ns["is_faithful"](draft, draft.replace("Two", "Three")))
        self.assertFalse(ns["is_faithful"](draft, draft.replace("00:01", "00:02")))
        self.assertTrue(ns["is_faithful"](draft, draft.replace("; ", ";\n")))
        def bad_llm(prompt):
            raise AssertionError("LLM must not be called")
        self.assertEqual(ns["polish"]({"draft": draft, "llm": bad_llm}), {"answer": draft, "used_llm": False})

if __name__ == "__main__":
    unittest.main()
