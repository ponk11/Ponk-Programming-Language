"""Semantic checks and friendly diagnostics for Ponk programs."""

from __future__ import annotations

from dataclasses import dataclass

from src.ast_nodes import (
    Assign,
    Binary,
    Break,
    Call,
    Clamp,
    Continue,
    Expr,
    ForEach,
    FunctionDef,
    If,
    Index,
    IndexAssign,
    Let,
    ListCreate,
    ListLiteral,
    Mutate,
    Name,
    Program,
    RangeLoop,
    Repeat,
    Return,
    Show,
    Statement,
    StringTemplate,
    Unary,
    While,
)


@dataclass(frozen=True)
class Diagnostic:
    line: int
    message: str
    source: str
    suggestion: str

    def format(self) -> str:
        return (
            f"Line {self.line}: {self.message}\n"
            f"  {self.source.strip()}\n"
            f"  Suggestion: {self.suggestion}"
        )


class SemanticAnalyzer:
    def __init__(self, source: str, target: str = "python"):
        self.source_lines = source.splitlines()
        self.target = target
        self.diagnostics: list[Diagnostic] = []
        self.scopes: list[set[str]] = [set()]
        self.functions: set[str] = set()
        self.loop_depth = 0
        self.function_depth = 0

    def analyze(self, program: Program) -> list[Diagnostic]:
        self.diagnostics.clear()
        self.scopes = [set()]
        self.functions = {
            statement.name
            for statement in program.statements
            if isinstance(statement, FunctionDef)
        }
        self._statements(program.statements)
        return list(self.diagnostics)

    def _report(self, line: int, message: str, suggestion: str) -> None:
        source = self.source_lines[line - 1] if 0 < line <= len(self.source_lines) else ""
        self.diagnostics.append(Diagnostic(line, message, source, suggestion))

    def _defined(self, name: str) -> bool:
        return any(name in scope for scope in reversed(self.scopes))

    def _expr(self, expression: Expr) -> None:
        if isinstance(expression, Name):
            if not self._defined(expression.identifier) and expression.identifier not in self.functions:
                self._report(
                    expression.location.line,
                    f"'{expression.identifier.replace('_', ' ')}' is used before it is defined.",
                    f"Declare it first with 'Let {expression.identifier.replace('_', ' ')} be ...'.",
                )
        elif isinstance(expression, Unary):
            self._expr(expression.operand)
        elif isinstance(expression, Binary):
            self._expr(expression.left)
            self._expr(expression.right)
        elif isinstance(expression, Call):
            if isinstance(expression.callee, Name):
                callee = expression.callee.identifier
                builtins = {
                    "len", "length", "abs", "min", "max", "sqrt", "square_root",
                    "str", "int", "float", "on_click", "on_board_click", "render_board",
                }
                if callee in {"on_click", "on_board_click", "render_board"} and self.target != "web":
                    self._report(
                        expression.location.line,
                        "Interactive board features are only available for the web target.",
                        "Build or preview this program with the web target.",
                    )
                if callee in {"on_click", "on_board_click", "render_board"} and (
                    len(expression.arguments) != 1
                    or not isinstance(expression.arguments[0], Name)
                    or (
                        callee != "render_board"
                        and expression.arguments[0].identifier not in self.functions
                    )
                ):
                    self._report(
                        expression.location.line,
                        "Interactive board setup requires one list name or defined action.",
                        "Render a named list as a game board and register a defined action for board clicks.",
                    )
                if callee not in self.functions and callee not in builtins and not self._defined(callee):
                    self._report(expression.location.line, f"Action '{callee.replace('_', ' ')}' is not defined.", "Define the action first with a 'To ...:' block.")
            else:
                self._expr(expression.callee)
            for argument in expression.arguments:
                self._expr(argument)
        elif isinstance(expression, ListLiteral):
            for item in expression.items:
                self._expr(item)
        elif isinstance(expression, Index):
            self._expr(expression.collection)
            self._expr(expression.index)
        elif isinstance(expression, StringTemplate):
            import re

            for name in re.findall(r"\{([A-Za-z_][A-Za-z0-9_ ]*)\}", expression.value):
                identifier = "_".join(name.lower().split())
                if not self._defined(identifier):
                    self._report(expression.location.line, f"'{name}' is used before it is defined.", f"Declare it first with 'Let {name} be ...'.")

    def _statements(self, statements: list[Statement]) -> None:
        for statement in statements:
            if isinstance(statement, Let):
                self._expr(statement.value)
                self.scopes[-1].add(statement.name)
            elif isinstance(statement, Assign):
                self._expr(statement.value)
                if not self._defined(statement.name):
                    self._report(statement.location.line, f"'{statement.name.replace('_', ' ')}' is assigned before it is defined.", "Declare it first with a 'Let ... be ...' statement.")
            elif isinstance(statement, IndexAssign):
                self._expr(statement.index)
                self._expr(statement.value)
                if not self._defined(statement.collection):
                    self._report(
                        statement.location.line,
                        f"'{statement.collection.replace('_', ' ')}' is updated before it is defined.",
                        "Declare the list first with a 'Let ... be ...' statement.",
                    )
            elif isinstance(statement, Mutate):
                self._expr(statement.value)
                if not self._defined(statement.name):
                    self._report(statement.location.line, f"'{statement.name.replace('_', ' ')}' is changed before it is defined.", "Declare it first with a 'Let ... be ...' statement.")
            elif isinstance(statement, Clamp):
                self._expr(statement.lower)
                self._expr(statement.upper)
                if not self._defined(statement.name):
                    self._report(statement.location.line, f"'{statement.name.replace('_', ' ')}' is clamped before it is defined.", "Declare it first with a 'Let ... be ...' statement.")
            elif isinstance(statement, Show):
                self._expr(statement.value)
            elif isinstance(statement, If):
                for branch in statement.branches:
                    if branch.condition:
                        self._expr(branch.condition)
                    self.scopes.append(set())
                    self._statements(branch.body)
                    self.scopes.pop()
            elif isinstance(statement, (While, Repeat)):
                self._expr(statement.condition if isinstance(statement, While) else statement.count)
                self.loop_depth += 1
                self.scopes.append(set())
                self._statements(statement.body)
                self.scopes.pop()
                self.loop_depth -= 1
            elif isinstance(statement, RangeLoop):
                self._expr(statement.start)
                self._expr(statement.end)
                self.loop_depth += 1
                self.scopes.append({statement.variable})
                self._statements(statement.body)
                self.scopes.pop()
                self.loop_depth -= 1
            elif isinstance(statement, ForEach):
                self._expr(statement.collection)
                self.loop_depth += 1
                self.scopes.append({statement.variable})
                self._statements(statement.body)
                self.scopes.pop()
                self.loop_depth -= 1
            elif isinstance(statement, FunctionDef):
                self.function_depth += 1
                self.scopes.append(set(statement.parameters))
                self._statements(statement.body)
                self.scopes.pop()
                self.function_depth -= 1
            elif isinstance(statement, Return):
                if not self.function_depth:
                    self._report(statement.location.line, "'Give back' can only be used inside an action.", "Move it inside a 'To ...:' action.")
                if statement.value:
                    self._expr(statement.value)
            elif isinstance(statement, (Break, Continue)) and not self.loop_depth:
                command = "Stop loop" if isinstance(statement, Break) else "Skip to next item"
                self._report(statement.location.line, f"'{command}' can only be used inside a loop.", "Move it inside a While, Repeat, or For each block.")
            elif isinstance(statement, ListCreate):
                for item in statement.items:
                    self._expr(item)
                self.scopes[-1].add(statement.name)


def analyze(program: Program, source: str, target: str = "python") -> list[Diagnostic]:
    return SemanticAnalyzer(source, target).analyze(program)
