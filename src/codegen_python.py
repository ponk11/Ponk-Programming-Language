"""Python 3 code generator for the supported Ponk language core."""

from __future__ import annotations

import re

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
    Literal,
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

_TEMPLATE_NAME = re.compile(r"\{([A-Za-z_][A-Za-z0-9_ ]*)\}")


def expression(node: Expr) -> str:
    if isinstance(node, Literal):
        return "None" if node.value is None else repr(node.value)
    if isinstance(node, Name):
        return node.identifier
    if isinstance(node, StringTemplate):
        parts: list[str] = []
        cursor = 0
        for match in _TEMPLATE_NAME.finditer(node.value):
            parts.append(repr(node.value[cursor : match.start()]))
            parts.append(f"str({_normalise(match.group(1))})")
            cursor = match.end()
        parts.append(repr(node.value[cursor:]))
        return " + ".join(part for part in parts if part != "''") or "''"
    if isinstance(node, Unary):
        return f"(not {expression(node.operand)})" if node.operator == "not" else f"(-{expression(node.operand)})"
    if isinstance(node, Binary):
        op = {"and": "and", "or": "or"}.get(node.operator, node.operator)
        return f"({expression(node.left)} {op} {expression(node.right)})"
    if isinstance(node, Call):
        callee = expression(node.callee)
        callee = {"length": "len", "sqrt": "math.sqrt", "square_root": "math.sqrt"}.get(callee, callee)
        return f"{callee}({', '.join(expression(arg) for arg in node.arguments)})"
    if isinstance(node, ListLiteral):
        return "[" + ", ".join(expression(item) for item in node.items) + "]"
    if isinstance(node, Index):
        return f"{expression(node.collection)}[({expression(node.index)}) - 1]"
    raise TypeError(f"Unsupported expression node: {type(node).__name__}")


def _normalise(value: str) -> str:
    return "_".join(value.lower().split())


def _emit_statements(statements: list[Statement], level: int = 0) -> list[str]:
    lines: list[str] = []
    indent = "    " * level
    for statement in statements:
        if not isinstance(statement, If):
            lines.append(f"{indent}# ponk-line:{statement.location.line}")
        if isinstance(statement, Let):
            lines.append(f"{indent}{statement.name} = {expression(statement.value)}")
        elif isinstance(statement, Assign):
            lines.append(f"{indent}{statement.name} = {expression(statement.value)}")
        elif isinstance(statement, IndexAssign):
            lines.append(
                f"{indent}{statement.collection}[({expression(statement.index)}) - 1] = "
                f"{expression(statement.value)}"
            )
        elif isinstance(statement, Mutate):
            lines.append(f"{indent}{statement.name} {statement.operator}= {expression(statement.value)}")
        elif isinstance(statement, Clamp):
            lines.append(f"{indent}{statement.name} = max({expression(statement.lower)}, min({statement.name}, {expression(statement.upper)}))")
        elif isinstance(statement, Show):
            lines.append(f"{indent}_ponk_show({statement.location.line}, {expression(statement.value)})")
        elif isinstance(statement, If):
            for index, branch in enumerate(statement.branches):
                lines.append(f"{indent}# ponk-line:{branch.location.line}")
                keyword = "if" if index == 0 else ("elif" if branch.condition is not None else "else")
                condition = f" {expression(branch.condition)}" if branch.condition is not None else ""
                lines.append(f"{indent}{keyword}{condition}:")
                lines.extend(_emit_statements(branch.body, level + 1) or [indent + "    pass"])
        elif isinstance(statement, While):
            lines.append(f"{indent}while {expression(statement.condition)}:")
            lines.extend(_emit_statements(statement.body, level + 1) or [indent + "    pass"])
        elif isinstance(statement, Repeat):
            lines.append(f"{indent}for _ponk_repeat in range(int({expression(statement.count)})):")
            lines.extend(_emit_statements(statement.body, level + 1) or [indent + "    pass"])
        elif isinstance(statement, RangeLoop):
            lines.append(f"{indent}for {statement.variable} in range(int({expression(statement.start)}), int({expression(statement.end)}) + 1):")
            lines.extend(_emit_statements(statement.body, level + 1) or [indent + "    pass"])
        elif isinstance(statement, ForEach):
            lines.append(f"{indent}for {statement.variable} in {expression(statement.collection)}:")
            lines.extend(_emit_statements(statement.body, level + 1) or [indent + "    pass"])
        elif isinstance(statement, FunctionDef):
            args = ", ".join(statement.parameters)
            lines.append(f"{indent}def {statement.name}({args}):")
            lines.extend(_emit_statements(statement.body, level + 1) or [indent + "    pass"])
        elif isinstance(statement, Return):
            lines.append(f"{indent}return {expression(statement.value)}" if statement.value else f"{indent}return")
        elif isinstance(statement, Break):
            lines.append(f"{indent}break")
        elif isinstance(statement, Continue):
            lines.append(f"{indent}continue")
        elif isinstance(statement, ListCreate):
            lines.append(f"{indent}{statement.name} = [{', '.join(expression(item) for item in statement.items)}]")
    return lines


def generate(program: Program) -> str:
    functions = [statement for statement in program.statements if isinstance(statement, FunctionDef)]
    executable = [statement for statement in program.statements if not isinstance(statement, FunctionDef)]
    body = _emit_statements(functions) + _emit_statements(executable)
    runtime = (
        "def _ponk_show(line, value):\n"
        "    print(value)\n"
        "    if os.environ.get(\"_PONK_STUDIO_OUTPUTS\") == \"1\":\n"
        "        record = {\"line\": line, \"output\": str(value)}\n"
        "        print(\"PONK_OUTPUT_EVENT:\" + json.dumps(record), file=sys.stderr)\n"
    )
    return (
        "import json\nimport math\nimport os\nimport sys\n\n"
        + runtime
        + "\n"
        + ("\n".join(body) if body else "pass")
        + "\n"
    )


generate_python = generate
