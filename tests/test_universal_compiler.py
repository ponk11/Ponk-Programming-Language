from __future__ import annotations

import unittest

from src import codegen_cpp, codegen_java, codegen_python, codegen_web
from src.ast_nodes import If, IndexAssign, RangeLoop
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
            "    Show me the score\n"
        )

        self.assertEqual(analyze(parse(source), source), [])

    def test_ignores_star_comments_and_accepts_module_declarations(self) -> None:
        source = (
            "*** This is a comment in plain English.\n"
            "Use helpers\n"
            "Let answer be 42\n"
            "*** Show this is still only a comment.\n"
            "Show answer\n"
        )

        self.assertEqual(analyze(parse(source), source), [])
        self.assertEqual(len(parse(source).statements), 3)

    def test_accepts_natural_assignments_comparisons_and_identifier_arguments(self) -> None:
        source = (
            "To add values from left and right:\n"
            "    Give back left plus right\n"
            "Let first value equal to 20\n"
            "Let second value is 22\n"
            "If first value is greater than or equal to 20:\n"
            "    Show add values from first value and second value\n"
        )

        self.assertEqual(analyze(parse(source), source), [])

    def test_parses_a_browser_click_action(self) -> None:
        source = (
            "Let score be 0\n"
            "To score point:\n"
            "    Add 1 to score\n"
            "On button click run score point\n"
        )
        program = parse(source)

        self.assertEqual(analyze(program, source, "web"), [])
        self.assertIn("only available for the web target", analyze(program, source)[0].message)

    def test_parses_one_based_list_cell_updates_and_board_actions(self) -> None:
        source = (
            'Let board be ["", "", "", "", "", "", "", "", ""]\n'
            "To mark cell from cell number:\n"
            '    Set board[cell number] to "X"\n'
            "Render board as a game board\n"
            "On board cell click run mark cell\n"
        )
        program = parse(source)

        self.assertIsInstance(program.statements[1].body[0], IndexAssign)
        self.assertEqual(analyze(program, source, "web"), [])
        self.assertIn("only available for the web target", analyze(program, source)[0].message)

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

    def test_rejects_unrecognized_prose_instead_of_echoing_it(self) -> None:
        with self.assertRaisesRegex(ParseError, "Unsupported statement"):
            parse("Make the website show a welcome message.\n")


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

    def test_web_target_renders_show_output_as_safe_page_text(self) -> None:
        web = codegen_web.generate(parse('Show "<script>alert(1)</script>".\n'))

        self.assertIn("line.textContent = String(value)", web)
        self.assertIn("ponkShow(`\\x3cscript>alert(1)\\x3c/script>`)", web)
        self.assertIn("main p:first-child", web)
        self.assertEqual(web.count("</script>"), 1)
        self.assertNotIn("console.log(", web)

    def test_web_target_registers_a_game_click_handler(self) -> None:
        source = (
            "Let score be 0\n"
            "To score point:\n"
            "    Add 1 to score\n"
            "    Show score\n"
            "On button click run score point\n"
        )
        web = codegen_web.generate(parse(source))

        self.assertIn("button.addEventListener('click', callback)", web)
        self.assertIn("ponkOnClick(score_point)", web)

    def test_web_target_renders_and_updates_an_interactive_board(self) -> None:
        source = (
            'Let board be ["", "", "", "", "", "", "", "", ""]\n'
            "To mark cell from cell number:\n"
            '    Set board[cell number] to "X"\n'
            "Render board as a game board\n"
            "On board cell click run mark cell\n"
        )
        web = codegen_web.generate(parse(source))

        self.assertIn("cell.dataset.cell = String(index)", web)
        self.assertIn("ponkRefreshBoard(board)", web)
        self.assertIn("ponkOnBoardClick(mark_cell)", web)

    def test_python_uses_one_based_list_indexes(self) -> None:
        python = codegen_python.generate(parse("Let values be [10, 20].\nShow values[1].\n"))
        self.assertIn("values[(1) - 1]", python)

    def test_square_root_uses_each_targets_math_library(self) -> None:
        source = "Show square root from 81.\n"
        program = parse(source)

        self.assertEqual(analyze(program, source), [])
        self.assertIn("math.sqrt(81)", codegen_python.generate(program))
        self.assertIn("std::sqrt(81)", codegen_cpp.generate(program))
        self.assertIn("Math.sqrt(81L)", codegen_java.generate(program))
        self.assertIn("Math.sqrt(81)", codegen_web.generate(program))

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
