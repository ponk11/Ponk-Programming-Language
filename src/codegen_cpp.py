"""C++20 source generator for the supported Ponk language core."""

from __future__ import annotations

import json

from src.ast_nodes import (
    Assign, Binary, Break, Call, Clamp, Continue, Expr, ForEach, FunctionDef,
    If, Index, IndexAssign, Let, ListCreate, ListLiteral, Literal, Mutate, Name, Program,
    RangeLoop, Repeat, Return, Show, Statement, StringTemplate, Unary, While,
)


def _name(value: str) -> str:
    return value


def expression(node: Expr) -> str:
    if isinstance(node, Literal):
        if node.value is None:
            return "nullptr"
        if isinstance(node.value, bool):
            return "true" if node.value else "false"
        return json.dumps(node.value) if isinstance(node.value, str) else repr(node.value)
    if isinstance(node, Name):
        return _name(node.identifier)
    if isinstance(node, StringTemplate):
        import re
        chunks = []
        cursor = 0
        for match in re.finditer(r"\{([A-Za-z_][A-Za-z0-9_ ]*)\}", node.value):
            chunks.append("std::string(" + json.dumps(node.value[cursor:match.start()]) + ")")
            chunks.append("ponk_string(" + "_".join(match.group(1).lower().split()) + ")")
            cursor = match.end()
        chunks.append("std::string(" + json.dumps(node.value[cursor:]) + ")")
        return " + ".join(chunks)
    if isinstance(node, Unary):
        return f"(!{expression(node.operand)})" if node.operator == "not" else f"(-{expression(node.operand)})"
    if isinstance(node, Binary):
        op = {"and": "&&", "or": "||", "**": "pow"}.get(node.operator, node.operator)
        if node.operator == "**":
            return f"std::pow({expression(node.left)}, {expression(node.right)})"
        return f"({expression(node.left)} {op} {expression(node.right)})"
    if isinstance(node, Call):
        if isinstance(node.callee, Name) and node.callee.identifier in {"length", "len"}:
            callee = "ponk_length"
        elif isinstance(node.callee, Name) and node.callee.identifier in {"sqrt", "square_root"}:
            callee = "std::sqrt"
        else:
            callee = expression(node.callee)
        return f"{callee}({', '.join(expression(arg) for arg in node.arguments)})"
    if isinstance(node, ListLiteral):
        return "std::vector<decltype(" + (expression(node.items[0]) if node.items else "0") + ")>{" + ", ".join(expression(item) for item in node.items) + "}"
    if isinstance(node, Index):
        return f"{expression(node.collection)}.at(static_cast<std::size_t>({expression(node.index)} - 1))"
    raise TypeError(type(node).__name__)


def _block(statements: list[Statement], depth: int) -> list[str]:
    pad = "    " * depth
    lines: list[str] = []
    for item in statements:
        if isinstance(item, Let):
            lines.append(f"{pad}auto {item.name} = {expression(item.value)};")
        elif isinstance(item, Assign):
            lines.append(f"{pad}{item.name} = {expression(item.value)};")
        elif isinstance(item, IndexAssign):
            lines.append(
                f"{pad}{item.collection}.at(static_cast<std::size_t>("
                f"{expression(item.index)} - 1)) = {expression(item.value)};"
            )
        elif isinstance(item, Mutate):
            lines.append(f"{pad}{item.name} {item.operator}= {expression(item.value)};")
        elif isinstance(item, Clamp):
            lines.append(f"{pad}{item.name} = std::clamp({item.name}, {expression(item.lower)}, {expression(item.upper)});")
        elif isinstance(item, Show):
            lines.append(f"{pad}std::cout << {expression(item.value)} << std::endl;")
        elif isinstance(item, If):
            for i, branch in enumerate(item.branches):
                if i == 0:
                    lines.append(f"{pad}if ({expression(branch.condition)}) {{")
                elif branch.condition is None:
                    lines.append(f"{pad}else {{")
                else:
                    lines.append(f"{pad}else if ({expression(branch.condition)}) {{")
                lines.extend(_block(branch.body, depth + 1) or [pad + "    ;"])
                lines.append(pad + "}")
        elif isinstance(item, While):
            lines.append(f"{pad}while ({expression(item.condition)}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, Repeat):
            lines.append(f"{pad}for (long long _ponk_repeat = 0; _ponk_repeat < {expression(item.count)}; ++_ponk_repeat) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, RangeLoop):
            lines.append(f"{pad}for (long long {item.variable} = {expression(item.start)}; {item.variable} <= {expression(item.end)}; ++{item.variable}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, ForEach):
            lines.append(f"{pad}for (const auto& {item.variable} : {expression(item.collection)}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, FunctionDef):
            lines.append(f"{pad}auto {item.name}({', '.join('auto ' + p for p in item.parameters)}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, Return):
            lines.append(f"{pad}return {expression(item.value)};" if item.value else f"{pad}return;")
        elif isinstance(item, Break):
            lines.append(f"{pad}break;")
        elif isinstance(item, Continue):
            lines.append(f"{pad}continue;")
        elif isinstance(item, ListCreate):
            values = ", ".join(expression(value) for value in item.items)
            elem = "decltype(" + expression(item.items[0]) + ")" if item.items else "int"
            lines.append(f"{pad}std::vector<{elem}> {item.name}{{{values}}};")
    return lines


def generate(program: Program) -> str:
    functions = [item for item in program.statements if isinstance(item, FunctionDef)]
    function_lines: list[str] = []
    for function in functions:
        function_lines.extend(_block([function], 0))
        function_lines.append("")
    body = _block([item for item in program.statements if not isinstance(item, FunctionDef)], 1)
    return (
        "#include <algorithm>\n#include <cmath>\n#include <iostream>\n"
        "#include <sstream>\n#include <string>\n#include <vector>\n\n"
        "template <class T> auto ponk_length(const T& value) { return value.size(); }\n\n"
        "template <class T> std::string ponk_string(const T& value) { std::ostringstream stream; stream << value; return stream.str(); }\n\n"
        + "\n".join(function_lines)
        + "int main() {\n" + ("\n".join(body) if body else "    return 0;") + "\n    return 0;\n}\n"
    )


generate_cpp = generate
