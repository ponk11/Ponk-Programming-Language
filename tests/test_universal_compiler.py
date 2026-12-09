from __future__ import annotations

import unittest

from src import codegen_cpp, codegen_java, codegen_python, codegen_web
from src.ast_nodes import If, Let, RangeLoop
from src.lexer_parser import ParseError, parse
from src.semantic_analyzer import analyze


class ParserTests(unittest.TestCase):
    def test_parses_variables_conditionals_and_inclusive_range(self) -> None:
        program = parse(
            'Let health be 100.\n'
            'If health is greater than 0:\n'
            '    Repeat with index from 1 to 3:\n'
            '        Add 1 to health.\n'
        )
        self.assertIsInstance(program.statements[1], If)
        nested = program.statements[1].branches[0].body[0]
        self.assertIsInstance(nested, RangeLoop)

    def test_string_period_is_not_treated_as_terminator(self) -> None:
        program = parse('Let message be "Ponk v1.0".\n')
        self.assertEqual(program.statements[0].value.value, "Ponk v1.0")

    def test_accepts_consistent_indentation_widths(self) -> None:
        source = 'If true:\n  If true:\n     Show "indented".\n'
        program = parse(source)

        self.assertEqual(analyze(program, source), [])

    def test_recognized_statements_do_not_require_terminal_periods(self) -> None:
        source = "Let total be 2\nAdd 3 to total\nShow total\n"

        self.assertEqual(analyze(parse(source), source), [])

    def test_accepts_conversational_english_statement_variants(self) -> None:
        source = (
            "I want to create a variable called score with the value 0\n"
            "Please increase score by 2\n"
            "When score is at least 2:\n"
            "    Display score\n"
        )

        self.assertEqual(analyze(parse(source), source), [])

    def test_english_comparison_words_do_not_split_identifier_names(self) -> None:
        source = (
            "Let island be 3\n"
            "If island is 3:\n"
            "    If island equals 3:\n"
            "        Show island\n"
        )

        self.assertEqual(analyze(parse(source), source), [])

    def test_reports_inconsistent_indentation(self) -> None:
        with self.assertRaisesRegex(ParseError, "Unexpected indentation"):
            parse("If true:\n  Show 1.\n   Show 2.\n")


class SemanticTests(unittest.TestCase):
    def test_reports_undefined_names_with_fix(self) -> None:
        source = "Show missing value.\n"
        diagnostics = analyze(parse(source), source)
        self.assertEqual(len(diagnostics), 1)
        self.assertIn("used before it is defined", diagnostics[0].message)
        self.assertIn("Let missing value be", diagnostics[0].suggestion)

    def test_accepts_loop_variables_and_function_parameters(self) -> None:
        source = (
            "To double (value):\n"
            "    Give back value times 2.\n"
            "Repeat with index from 1 to 2:\n"
            "    Show double(index).\n"
        )
        self.assertEqual(analyze(parse(source), source), [])

    def test_parses_typed_natural_action_signatures_and_calls(self) -> None:
        source = (
            "To calculate bullet drop from distance (decimal) and gravity (decimal):\n"
            "    Give back distance times gravity.\n"
            "Let drop be calculate bullet drop from 3.0 and 9.81.\n"
        )
        program = parse(source)
        function = program.statements[0]
        self.assertEqual(function.name, "calculate_bullet_drop")
        self.assertEqual(function.parameters, ["distance", "gravity"])
        self.assertEqual(function.parameter_types, ["decimal", "decimal"])
        self.assertEqual(analyze(program, source), [])


class CodeGenerationTests(unittest.TestCase):
    SOURCE = (
        "Let score be 0.\n"
        "Repeat with index from 1 to 2:\n"
        "    Add index to score.\n"
        'Show "Score: {score}".\n'
    )

    def test_generates_all_four_target_formats(self) -> None:
        program = parse(self.SOURCE)
        python = codegen_python.generate(program)
        cpp = codegen_cpp.generate(program)
        java = codegen_java.generate(program)
        web = codegen_web.generate(program)
        self.assertIn("range(int(1), int(2) + 1)", python)
        self.assertIn("#include <algorithm>", cpp)
        self.assertIn("class Main", java)
        self.assertIn("<!doctype html>", web)

    def test_python_uses_one_based_list_indexes(self) -> None:
        python = codegen_python.generate(parse("Let values be [10, 20].\nShow values[1].\n"))
        self.assertIn("values[(1) - 1]", python)

    def test_java_uses_declared_function_parameter_types(self) -> None:
        source = (
            "To scale (value (decimal)):\n"
            "    Give back value times 2.\n"
            "Show scale from 3.0.\n"
        )
        java = codegen_java.generate(parse(source))
        self.assertIn("static double scale(double value)", java)
        self.assertIn("scale(3.0)", java)


if __name__ == "__main__":
    unittest.main()
