"""HTML5 and JavaScript generator for the supported Ponk language core."""

from __future__ import annotations

import json

from src.ast_nodes import (
    Assign, Binary, Break, Call, Clamp, Continue, Expr, ForEach, FunctionDef,
    If, Index, Let, ListCreate, ListLiteral, Literal, Mutate, Name, Program,
    RangeLoop, Repeat, Return, Show, Statement, StringTemplate, Unary, While,
)


def expression(node: Expr) -> str:
    if isinstance(node, Literal):
        return json.dumps(node.value)
    if isinstance(node, Name):
        return node.identifier
    if isinstance(node, StringTemplate):
        import re
        parts = []
        cursor = 0
        for match in re.finditer(r"\{([A-Za-z_][A-Za-z0-9_ ]*)\}", node.value):
            parts.append(node.value[cursor:match.start()].replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${"))
            parts.append("${" + "_".join(match.group(1).lower().split()) + "}")
            cursor = match.end()
        parts.append(node.value[cursor:].replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${"))
        return "`" + "".join(parts) + "`"
    if isinstance(node, Unary):
        return f"(!{expression(node.operand)})" if node.operator == "not" else f"(-{expression(node.operand)})"
    if isinstance(node, Binary):
        return f"({expression(node.left)} { {'and': '&&', 'or': '||'}.get(node.operator, node.operator) } {expression(node.right)})"
    if isinstance(node, Call):
        callee = "ponkLength" if isinstance(node.callee, Name) and node.callee.identifier in {"length", "len"} else expression(node.callee)
        return f"{callee}({', '.join(expression(arg) for arg in node.arguments)})"
    if isinstance(node, ListLiteral):
        return "[" + ", ".join(expression(item) for item in node.items) + "]"
    if isinstance(node, Index):
        return f"{expression(node.collection)}[({expression(node.index)}) - 1]"
    raise TypeError(type(node).__name__)


def _block(statements: list[Statement], depth: int) -> list[str]:
    pad = "  " * depth
    lines: list[str] = []
    for item in statements:
        if isinstance(item, Let):
            lines.append(f"{pad}let {item.name} = {expression(item.value)};")
        elif isinstance(item, Assign):
            lines.append(f"{pad}{item.name} = {expression(item.value)};")
        elif isinstance(item, Mutate):
            lines.append(f"{pad}{item.name} {item.operator}= {expression(item.value)};")
        elif isinstance(item, Clamp):
            lines.append(f"{pad}{item.name} = Math.max({expression(item.lower)}, Math.min({item.name}, {expression(item.upper)}));")
        elif isinstance(item, Show):
            lines.append(f"{pad}console.log({expression(item.value)});")
        elif isinstance(item, If):
            for i, branch in enumerate(item.branches):
                if i == 0:
                    lines.append(f"{pad}if ({expression(branch.condition)}) {{")
                elif branch.condition is None:
                    lines.append(f"{pad}else {{")
                else:
                    lines.append(f"{pad}else if ({expression(branch.condition)}) {{")
                lines.extend(_block(branch.body, depth + 1) or [pad + "  ;"])
                lines.append(pad + "}")
        elif isinstance(item, While):
            lines.append(f"{pad}while ({expression(item.condition)}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "  ;"])
            lines.append(pad + "}")
        elif isinstance(item, Repeat):
            lines.append(f"{pad}for (let _ponkRepeat = 0; _ponkRepeat < {expression(item.count)}; _ponkRepeat++) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "  ;"])
            lines.append(pad + "}")
        elif isinstance(item, RangeLoop):
            lines.append(f"{pad}for (let {item.variable} = {expression(item.start)}; {item.variable} <= {expression(item.end)}; {item.variable}++) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "  ;"])
            lines.append(pad + "}")
        elif isinstance(item, ForEach):
            lines.append(f"{pad}for (const {item.variable} of {expression(item.collection)}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "  ;"])
            lines.append(pad + "}")
        elif isinstance(item, FunctionDef):
            lines.append(f"{pad}function {item.name}({', '.join(item.parameters)}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "  ;"])
            lines.append(pad + "}")
        elif isinstance(item, Return):
            lines.append(f"{pad}return {expression(item.value)};" if item.value else f"{pad}return;")
        elif isinstance(item, Break):
            lines.append(f"{pad}break;")
        elif isinstance(item, Continue):
            lines.append(f"{pad}continue;")
        elif isinstance(item, ListCreate):
            lines.append(f"{pad}let {item.name} = [{', '.join(expression(value) for value in item.items)}];")
    return lines


def generate(program: Program) -> str:
    js = "\n".join(_block(program.statements, 0))
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n"
        "  <meta charset=\"utf-8\">\n  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "  <title>Ponk program</title>\n</head>\n<body>\n"
        "  <main id=\"app\"></main>\n  <script>\n"
        "    const ponkLength = value => value.length;\n"
        + (js + "\n" if js else "")
        + "  </script>\n</body>\n</html>\n"
    )


generate_web = generate
