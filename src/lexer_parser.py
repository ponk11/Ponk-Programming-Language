"""Indentation-aware lexer and recursive-descent parser for Ponk's core syntax."""

from __future__ import annotations

import re
import json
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
    IfBranch,
    Index,
    IndexAssign,
    Let,
    ListCreate,
    ListLiteral,
    Literal,
    ModuleImport,
    Mutate,
    Name,
    Program,
    RangeLoop,
    Repeat,
    Return,
    Show,
    SourceLocation,
    Statement,
    StringTemplate,
    Unary,
    While,
)


class ParseError(ValueError):
    """A source error with a location and actionable suggestion."""

    def __init__(self, message: str, line: int, column: int = 1, suggestion: str = ""):
        self.message = message
        self.line = line
        self.column = column
        self.suggestion = suggestion
        hint = f" Suggestion: {suggestion}" if suggestion else ""
        super().__init__(f"Line {line}, column {column}: {message}.{hint}")


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


@dataclass
class _SourceLine:
    indent: int
    text: str
    number: int


_NOISE = {"the", "a", "an", "please", "then", "currently", "now"}
_OPERATORS = {
    "is greater than or equal to": (">=", 3),
    "greater than or equal to": (">=", 3),
    "is less than or equal to": ("<=", 3),
    "less than or equal to": ("<=", 3),
    "is not equal to": ("!=", 3),
    "does not equal": ("!=", 3),
    "doesn't equal": ("!=", 3),
    "isn't": ("!=", 3),
    "not equal to": ("!=", 3),
    "is not": ("!=", 3),
    "is equal to": ("==", 3),
    "equal to": ("==", 3),
    "equals": ("==", 3),
    "is": ("==", 3),
    "is greater than": (">", 3),
    "greater than": (">", 3),
    "is less than": ("<", 3),
    "less than": ("<", 3),
    "is at least": (">=", 3),
    "at least": (">=", 3),
    "is at most": ("<=", 3),
    "at most": ("<=", 3),
    "divided by": ("/", 4),
    "to the power of": ("**", 5),
    "joined with": ("+", 2),
    "plus": ("+", 2),
    "minus": ("-", 2),
    "times": ("*", 3),
    "modulo": ("%", 3),
    "and": ("and", 1),
    "or": ("or", 0),
}
_OPERATOR_PATTERN = "|".join(
    re.escape(value) for value in sorted(_OPERATORS, key=len, reverse=True)
)
_OPERATOR_PRECEDENCE = {
    symbol: precedence for symbol, precedence in _OPERATORS.values()
}
_EXPR_TOKEN = re.compile(
    rf'\s*(?:(?P<string>"(?:\\.|[^"\\])*")|(?P<number>\d[\d_]*(?:\.\d[\d_]*)?)|'
    rf'(?P<operator>(?<![A-Za-z0-9_])(?:{_OPERATOR_PATTERN})(?![A-Za-z0-9_]))|(?P<punct>[(),\[\]])|'
    r"(?P<word>[A-Za-z_][A-Za-z0-9_]*))",
    re.IGNORECASE,
)
_LET = re.compile(
    r"Let\s+(.+?)\s+(?:be|is|equal(?:\s+to)?)\s+"
    r"(?:(a whole number|a decimal|text|truth value)\s+starting at\s+)?(.+)",
    re.IGNORECASE,
)
_INDEX_ASSIGN = re.compile(
    r"Set\s+(.+?)\s*\[\s*(.+)\s*\]\s+(?:to|equal(?:\s+to)?)\s+(.+)",
    re.IGNORECASE,
)
_ASSIGN = re.compile(r"Set\s+(.+?)\s+(?:to|equal(?:\s+to)?)\s+(.+)", re.IGNORECASE)
_ADD = re.compile(r"Add\s+(.+?)\s+to\s+(.+)", re.IGNORECASE)
_SUBTRACT = re.compile(r"Subtract\s+(.+?)\s+from\s+(.+)", re.IGNORECASE)
_MULTIPLY = re.compile(r"Multiply\s+(.+?)\s+by\s+(.+)", re.IGNORECASE)
_DIVIDE = re.compile(r"Divide\s+(.+?)\s+by\s+(.+)", re.IGNORECASE)
_CLAMP = re.compile(r"Clamp\s+(.+?)\s+between\s+(.+?)\s+and\s+(.+)", re.IGNORECASE)
_MAKE_LIST = re.compile(
    r"Make\s+(?:an?\s+)?(?:empty\s+)?list(?:\s+of\s+.+?)?\s+called\s+(.+?)(?:\s+with\s+(.+))?",
    re.IGNORECASE,
)
_REPEAT_RANGE = re.compile(
    r"Repeat\s+with\s+(.+?)\s+from\s+(.+?)\s+to\s+(.+)", re.IGNORECASE
)
_FOR_EACH = re.compile(r"For\s+each\s+(.+?)\s+in\s+(.+)", re.IGNORECASE)
_FUNCTION = re.compile(r"To\s+(.+?)\s*(?:\((.*?)\))?", re.IGNORECASE)
_DISPLAY = re.compile(r"(?:print(?:\s+out)?|display|say|write|tell\s+me|show\s+me)\s+(.+)", re.IGNORECASE)
_DECLARE = re.compile(
    r"(?:create|make|define)\s+(?:a\s+)?variable\s+(?:called|named)\s+(.+?)\s+"
    r"(?:with\s+(?:the\s+)?value|as)\s+(.+)",
    re.IGNORECASE,
)
_CHANGE = re.compile(r"(?:change|update)\s+(.+?)\s+to\s+(.+)", re.IGNORECASE)
_MAKE_EQUAL = re.compile(r"make\s+(.+?)\s+equal\s+to\s+(.+)", re.IGNORECASE)
_INCREASE = re.compile(r"(increase|decrease)\s+(.+?)\s+by\s+(.+)", re.IGNORECASE)
_ON_CLICK = re.compile(
    r"(?:on\s+(?:button|screen)\s+click\s+run|"
    r"when\s+(?:the\s+)?(?:player|user)\s+clicks?,?\s+run)\s+(.+)",
    re.IGNORECASE,
)
_RENDER_BOARD = re.compile(
    r"(?:render|draw)\s+(.+?)\s+as\s+(?:a\s+)?game\s+board",
    re.IGNORECASE,
)
_ON_BOARD_CLICK = re.compile(
    r"on\s+board\s+cell\s+click\s+run\s+(.+)",
    re.IGNORECASE,
)
_MODULE_IMPORT = re.compile(r"(?:use|import)\s+([A-Za-z][A-Za-z0-9 _-]*)", re.IGNORECASE)


def _strip_period(text: str) -> str:
    quoted = False
    escaped = False
    last = len(text) - 1
    while last >= 0 and text[last].isspace():
        last -= 1
    if last < 0 or text[last] != ".":
        return text.strip()
    for char in text[:last]:
        if escaped:
            escaped = False
        elif char == "\\" and quoted:
            escaped = True
        elif char == '"':
            quoted = not quoted
    return text[:last].rstrip() if not quoted else text.strip()


def _remove_inline_note(text: str) -> str:
    quoted = False
    escaped = False
    depth = 0
    for index, char in enumerate(text):
        if escaped:
            escaped = False
        elif char == "\\" and quoted:
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted and char == "(":
            depth += 1
            if text[index + 1 :].lstrip().lower().startswith("aside:"):
                return text[:index].rstrip()
        elif not quoted and char == ")" and depth:
            depth -= 1
    return text


def tokenize(source: str) -> list[Token]:
    """Return indentation/newline tokens while preserving source locations."""
    result: list[Token] = []
    indent_stack = [0]
    for number, raw in enumerate(source.splitlines(), 1):
        prefix = raw[: len(raw) - len(raw.lstrip())]
        leading = len(prefix.expandtabs(4))
        text = _remove_inline_note(raw[len(prefix) :]).strip()
        if not text or text.startswith("Note:") or text.startswith("#") or text.startswith("***"):
            continue
        if leading > indent_stack[-1]:
            indent_stack.append(leading)
            result.append(Token("INDENT", "", number, 1))
        while leading < indent_stack[-1]:
            indent_stack.pop()
            result.append(Token("DEDENT", "", number, 1))
        if leading != indent_stack[-1]:
            raise ParseError("Indentation does not match an earlier block", number, 1)
        result.append(Token("LINE", text, number, leading + 1))
        result.append(Token("NEWLINE", "", number, len(raw) + 1))
    while len(indent_stack) > 1:
        indent_stack.pop()
        result.append(Token("DEDENT", "", len(source.splitlines()) + 1, 1))
    return result


def _normalise_name(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9_]+", text.lower())
    return "_".join(word for word in words if word not in _NOISE)


class _ExpressionParser:
    def __init__(self, text: str, line: int):
        self.line = line
        self.tokens: list[tuple[str, str]] = []
        index = 0
        while index < len(text):
            match = _EXPR_TOKEN.match(text, index)
            if not match:
                if text[index:].strip() == ".":
                    break
                raise ParseError(f"Unrecognized expression text {text[index:]!r}", line, index + 1, "Use a supported word operator such as 'plus' or 'is equal to'.")
            kind = match.lastgroup
            assert kind is not None
            value = match.group(kind)
            if kind == "word" and value.lower() in _NOISE:
                index = match.end()
                continue
            if kind == "operator":
                value = _OPERATORS[value.lower()][0]
            self.tokens.append((kind, value))
            index = match.end()
        self.position = 0

    def parse(self) -> Expr:
        if not self.tokens:
            raise ParseError("Expected an expression", self.line)
        expression = self._binary(0)
        if self.position != len(self.tokens):
            raise ParseError(f"Unexpected token {self.tokens[self.position][1]!r}", self.line, suggestion="Check the expression and its operators.")
        return expression

    def _binary(self, minimum: int) -> Expr:
        left = self._atom()
        while self.position < len(self.tokens):
            kind, op = self.tokens[self.position]
            precedence = _OPERATOR_PRECEDENCE.get(op, -1)
            if kind != "operator" or precedence < minimum:
                break
            self.position += 1
            right = self._binary(precedence + 1)
            left = Binary(SourceLocation(self.line), left, op, right)
        return left

    def _atom(self) -> Expr:
        if self.position >= len(self.tokens):
            raise ParseError("Expected a value", self.line)
        kind, value = self.tokens[self.position]
        self.position += 1
        location = SourceLocation(self.line)
        if kind == "operator" and value == "-":
            return Unary(location, "-", self._atom())
        if kind == "punct" and value == "(":
            expr = self._binary(0)
            self._expect(")")
            return expr
        if kind == "string":
            return StringTemplate(location, json.loads(value))
        if kind == "number":
            return Literal(location, float(value.replace("_", "")) if "." in value else int(value.replace("_", "")))
        if kind == "word":
            lowered = value.lower()
            if lowered in {"true", "yes"}:
                return Literal(location, True)
            if lowered in {"false", "no"}:
                return Literal(location, False)
            if lowered in {"nothing", "empty"}:
                return Literal(location, None)
            if lowered == "not":
                return Unary(location, "not", self._atom())
            words = [value]
            while self.position < len(self.tokens) and self.tokens[self.position][0] == "word":
                words.append(self.tokens[self.position][1])
                self.position += 1
            name = Name(location, _normalise_name(" ".join(words)))
            if self._accept("("):
                args: list[Expr] = []
                if not self._accept(")"):
                    while True:
                        args.append(self._binary(0))
                        if self._accept(")"):
                            break
                        self._expect(",")
                return Call(location, name, args)
            expression: Expr = name
            while self._accept("["):
                item_index = self._binary(0)
                self._expect("]")
                expression = Index(location, expression, item_index)
            return expression
        if kind == "punct" and value == "[":
            items: list[Expr] = []
            if not self._accept("]"):
                while True:
                    items.append(self._binary(0))
                    if self._accept("]"):
                        break
                    self._expect(",")
            return ListLiteral(location, items)
        raise ParseError(f"Expected a value, found {value!r}", self.line)

    def _accept(self, value: str) -> bool:
        if self.position < len(self.tokens) and self.tokens[self.position][1] == value:
            self.position += 1
            return True
        return False

    def _expect(self, value: str) -> None:
        if not self._accept(value):
            raise ParseError(f"Expected {value!r}", self.line)


def parse_expression(text: str, line: int = 1) -> Expr:
    natural_call = re.fullmatch(r"\s*(.+?)\s+from\s+(.+)\s*", text, re.IGNORECASE)
    if natural_call:
        function_name, raw_arguments = natural_call.groups()
        arguments = [
            parse_expression(part, line)
            for part in re.split(r"\s+and\s+", raw_arguments, flags=re.IGNORECASE)
        ]
        return Call(
            SourceLocation(line),
            Name(SourceLocation(line), _normalise_name(function_name)),
            arguments,
        )
    return _ExpressionParser(text, line).parse()


class Parser:
    def __init__(self, source: str):
        self.lines = [
            _SourceLine(token.column - 1, token.value, token.line)
            for token in tokenize(source)
            if token.kind == "LINE"
        ]
        self.index = 0

    def parse(self) -> Program:
        statements = self._block(0)
        if self.index != len(self.lines):
            current = self.lines[self.index]
            raise ParseError("Unexpected indentation", current.number)
        return Program(SourceLocation(1), statements)

    def _block(self, indent: int) -> list[Statement]:
        statements: list[Statement] = []
        while self.index < len(self.lines):
            current = self.lines[self.index]
            if current.indent < indent:
                break
            if current.indent > indent:
                raise ParseError("Unexpected indentation", current.number)
            self.index += 1
            statement = self._statement(current)
            if isinstance(statement, If):
                statements.append(statement)
                while self.index < len(self.lines) and self.lines[self.index].indent == indent and self.lines[self.index].text.lower().startswith(("otherwise:", "otherwise if ")):
                    branch_line = self.lines[self.index]
                    self.index += 1
                    condition_text = branch_line.text[:-1].strip()
                    condition = None if condition_text.lower() == "otherwise" else parse_expression(condition_text[len("otherwise if "):], branch_line.number)
                    body = self._required_block(indent, branch_line.number)
                    statement.branches.append(IfBranch(SourceLocation(branch_line.number), condition, body))
                continue
            statements.append(statement)
        return statements

    def _required_block(self, indent: int, line: int) -> list[Statement]:
        if self.index >= len(self.lines) or self.lines[self.index].indent <= indent:
            raise ParseError("Expected an indented block", line, suggestion="Indent the block consistently.")
        return self._block(self.lines[self.index].indent)

    def _statement(self, source_line: _SourceLine) -> Statement:
        text = _strip_period(source_line.text)
        line = source_line.number
        loc = SourceLocation(line)
        while True:
            conversational_prefix = re.match(
                r"^(?:and\s+then|please|then|now|also|i\s+want\s+to|"
                r"i\s+would\s+like\s+to|i'd\s+like\s+to)\b\s*",
                text,
                re.IGNORECASE,
            )
            if not conversational_prefix:
                break
            text = text[conversational_prefix.end() :].lstrip()

        match = _LET.fullmatch(text)
        if match:
            name, declared_type, value = match.groups()
            return Let(loc, _normalise_name(name), parse_expression(value, line), declared_type)
        match = _MODULE_IMPORT.fullmatch(text)
        if match:
            return ModuleImport(loc, _normalise_name(match.group(1)))
        match = _DECLARE.fullmatch(text)
        if match:
            name, value = match.groups()
            return Let(loc, _normalise_name(name), parse_expression(value, line))
        match = _INDEX_ASSIGN.fullmatch(text)
        if match:
            collection, index, value = match.groups()
            return IndexAssign(
                loc,
                _normalise_name(collection),
                parse_expression(index, line),
                parse_expression(value, line),
            )
        match = _ASSIGN.fullmatch(text)
        if match:
            name, value = match.groups()
            return Assign(loc, _normalise_name(name), parse_expression(value, line))
        match = _CHANGE.fullmatch(text) or _MAKE_EQUAL.fullmatch(text)
        if match:
            name, value = match.groups()
            return Assign(loc, _normalise_name(name), parse_expression(value, line))
        match = _ADD.fullmatch(text)
        if match:
            value, name = match.groups()
            return Mutate(loc, _normalise_name(name), "+", parse_expression(value, line))
        match = _INCREASE.fullmatch(text)
        if match:
            direction, name, value = match.groups()
            operator = "+" if direction.lower() == "increase" else "-"
            return Mutate(loc, _normalise_name(name), operator, parse_expression(value, line))
        match = _SUBTRACT.fullmatch(text)
        if match:
            value, name = match.groups()
            return Mutate(loc, _normalise_name(name), "-", parse_expression(value, line))
        match = _MULTIPLY.fullmatch(text)
        if match:
            name, value = match.groups()
            return Mutate(loc, _normalise_name(name), "*", parse_expression(value, line))
        match = _DIVIDE.fullmatch(text)
        if match:
            name, value = match.groups()
            return Mutate(loc, _normalise_name(name), "/", parse_expression(value, line))
        match = _CLAMP.fullmatch(text)
        if match:
            name, lower, upper = match.groups()
            return Clamp(loc, _normalise_name(name), parse_expression(lower, line), parse_expression(upper, line))
        match = _MAKE_LIST.fullmatch(text)
        if match:
            name, values = match.groups()
            items = [] if not values else [parse_expression(part, line) for part in re.split(r",\s*|,\s*and\s+|\s+and\s+", values)]
            return ListCreate(loc, _normalise_name(name), items)
        if text.lower().startswith("if ") and text.endswith(":"):
            condition = parse_expression(text[3:-1], line)
            body = self._required_block(source_line.indent, line)
            return If(loc, [IfBranch(loc, condition, body)])
        if text.lower().startswith("when ") and text.endswith(":"):
            condition = parse_expression(text[5:-1], line)
            body = self._required_block(source_line.indent, line)
            return If(loc, [IfBranch(loc, condition, body)])
        if text.lower().startswith("while ") and text.endswith(":"):
            return While(loc, parse_expression(text[6:-1], line), self._required_block(source_line.indent, line))
        if text.lower().startswith("repeat ") and text.lower().endswith(" times:"):
            count = text[7:-7].strip()
            return Repeat(loc, parse_expression(count, line), self._required_block(source_line.indent, line))
        match = _REPEAT_RANGE.fullmatch(text[:-1]) if text.endswith(":") else None
        if match:
            variable, start, end = match.groups()
            return RangeLoop(loc, _normalise_name(variable), parse_expression(start, line), parse_expression(end, line), self._required_block(source_line.indent, line))
        match = _FOR_EACH.fullmatch(text[:-1]) if text.endswith(":") else None
        if match:
            variable, collection = match.groups()
            return ForEach(loc, _normalise_name(variable), parse_expression(collection, line), self._required_block(source_line.indent, line))
        if text.lower().startswith("to ") and text.endswith(":"):
            declaration = text[:-1][3:].strip()
            natural_signature = re.fullmatch(r"(.+?)\s+from\s+(.+)", declaration, re.IGNORECASE)
            if natural_signature:
                name, raw_parameters = natural_signature.groups()
                parameter_parts = re.split(r"\s+and\s+", raw_parameters, flags=re.IGNORECASE)
            else:
                match = _FUNCTION.fullmatch(text[:-1])
                assert match
                name, raw_parameters = match.groups()
                parameter_parts = re.split(r",\s*|\s+and\s+", raw_parameters) if raw_parameters else []
            parameters: list[str] = []
            parameter_types: list[str] = []
            for parameter in parameter_parts:
                typed_parameter = re.fullmatch(r"\s*(.+?)\s*\((whole number|decimal|text|truth value)\)\s*", parameter, re.IGNORECASE)
                if typed_parameter:
                    parameter_name, parameter_type = typed_parameter.groups()
                    parameter_types.append(parameter_type.lower())
                else:
                    parameter_name = parameter.strip()
                    parameter_types.append("")
                parameters.append(_normalise_name(parameter_name))
            body = self._required_block(source_line.indent, line)
            return FunctionDef(loc, _normalise_name(name), parameters, body, parameter_types)
        if text.lower().startswith("give back "):
            return Return(loc, parse_expression(text[10:], line))
        if text.lower() == "stop action":
            return Return(loc)
        if text.lower() == "stop loop":
            return Break(loc)
        if text.lower() == "skip to next item":
            return Continue(loc)
        match = _RENDER_BOARD.fullmatch(text)
        if match:
            board = Name(loc, _normalise_name(match.group(1)))
            return Show(loc, Call(loc, Name(loc, "render_board"), [board]))
        match = _ON_BOARD_CLICK.fullmatch(text)
        if match:
            action = Name(loc, _normalise_name(match.group(1)))
            return Show(loc, Call(loc, Name(loc, "on_board_click"), [action]))
        match = _ON_CLICK.fullmatch(text)
        if match:
            return Show(loc, parse_expression(f"on click from {match.group(1)}", line))
        match = _DISPLAY.fullmatch(text)
        if match:
            return Show(loc, parse_expression(match.group(1), line))
        if text.lower().startswith("show "):
            return Show(loc, parse_expression(text[5:], line))
        if text.lower().endswith(":"):
            raise ParseError(f"Unsupported block header {text!r}", line, suggestion="Use If, While, Repeat, For each, or To.")
        raise ParseError(
            f"Unsupported statement {source_line.text!r}",
            line,
            suggestion="Use a supported Ponk statement such as 'Show ...' to display text.",
        )


def parse(source: str) -> Program:
    return Parser(source).parse()
