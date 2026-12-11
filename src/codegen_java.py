"""Java source generator for the supported Ponk language core."""

from __future__ import annotations

import json

from src.ast_nodes import (
    Assign, Binary, Break, Call, Clamp, Continue, Expr, ForEach, FunctionDef,
    If, Index, IndexAssign, Let, ListCreate, ListLiteral, Literal, Mutate, Name, Program,
    RangeLoop, Repeat, Return, Show, Statement, StringTemplate, Unary, While,
)


def expression(node: Expr) -> str:
    if isinstance(node, Literal):
        if node.value is None:
            return "null"
        if isinstance(node.value, bool):
            return str(node.value).lower()
        if isinstance(node.value, str):
            return json.dumps(node.value)
        if isinstance(node.value, int):
            return f"{node.value}L"
        return repr(node.value)
    if isinstance(node, Name):
        return node.identifier
    if isinstance(node, StringTemplate):
        import re
        parts = []
        cursor = 0
        for match in re.finditer(r"\{([A-Za-z_][A-Za-z0-9_ ]*)\}", node.value):
            parts.append(json.dumps(node.value[cursor:match.start()]))
            parts.append("_".join(match.group(1).lower().split()))
            cursor = match.end()
        parts.append(json.dumps(node.value[cursor:]))
        return " + ".join(part for part in parts if part != '""') or '""'
    if isinstance(node, Unary):
        return f"(!{expression(node.operand)})" if node.operator == "not" else f"(-{expression(node.operand)})"
    if isinstance(node, Binary):
        op = {"and": "&&", "or": "||", "**": "Math.pow"}.get(node.operator, node.operator)
        if node.operator == "**":
            return f"Math.pow({expression(node.left)}, {expression(node.right)})"
        return f"({expression(node.left)} {op} {expression(node.right)})"
    if isinstance(node, Call):
        if isinstance(node.callee, Name) and node.callee.identifier in {"length", "len"}:
            callee = "ponkLength"
        elif isinstance(node.callee, Name) and node.callee.identifier in {"sqrt", "square_root"}:
            callee = "Math.sqrt"
        else:
            callee = expression(node.callee)
        return f"{callee}({', '.join(expression(arg) for arg in node.arguments)})"
    if isinstance(node, ListLiteral):
        return "new java.util.ArrayList<>(java.util.Arrays.asList(" + ", ".join(expression(i) for i in node.items) + "))"
    if isinstance(node, Index):
        return f"{expression(node.collection)}.get((int) ({expression(node.index)} - 1))"
    raise TypeError(type(node).__name__)


def _java_type(ponk_type: str) -> str:
    return {
        "whole number": "long",
        "decimal": "double",
        "text": "String",
        "truth value": "boolean",
    }.get(ponk_type, "Object")


def _infer_return_type(statements: list[Statement], names: dict[str, str]) -> str:
    for statement in statements:
        if isinstance(statement, Return) and statement.value is not None:
            value = statement.value
            if isinstance(value, StringTemplate):
                return "String"
            if isinstance(value, Literal):
                if isinstance(value.value, bool):
                    return "boolean"
                if isinstance(value.value, str):
                    return "String"
                if isinstance(value.value, float):
                    return "double"
                if isinstance(value.value, int):
                    return "long"
            if isinstance(value, Name):
                return names.get(value.identifier, "Object")
            if isinstance(value, Binary):
                if value.operator in {"==", "!=", ">", "<", ">=", "<=", "and", "or"}:
                    return "boolean"
                if value.operator == "+" and (
                    isinstance(value.left, StringTemplate)
                    or isinstance(value.right, StringTemplate)
                    or names.get(getattr(value.left, "identifier", ""), "") == "String"
                    or names.get(getattr(value.right, "identifier", ""), "") == "String"
                ):
                    return "String"
                left = names.get(getattr(value.left, "identifier", ""), "")
                right = names.get(getattr(value.right, "identifier", ""), "")
                if "double" in {left, right} or isinstance(value.left, Literal) and isinstance(value.left.value, float) or isinstance(value.right, Literal) and isinstance(value.right.value, float):
                    return "double"
                if left == "long" or right == "long" or isinstance(value.left, Literal) and isinstance(value.left.value, int) or isinstance(value.right, Literal) and isinstance(value.right.value, int):
                    return "long"
    return "Object"


def _block(statements: list[Statement], depth: int) -> list[str]:
    pad = "    " * depth
    lines: list[str] = []
    for item in statements:
        if isinstance(item, Let):
            declaration = "Object" if isinstance(item.value, Literal) and item.value.value is None else "var"
            lines.append(f"{pad}{declaration} {item.name} = {expression(item.value)};")
        elif isinstance(item, Assign):
            lines.append(f"{pad}{item.name} = {expression(item.value)};")
        elif isinstance(item, IndexAssign):
            lines.append(
                f"{pad}{item.collection}.set((int) ({expression(item.index)} - 1), "
                f"{expression(item.value)});"
            )
        elif isinstance(item, Mutate):
            lines.append(f"{pad}{item.name} {item.operator}= {expression(item.value)};")
        elif isinstance(item, Clamp):
            lines.append(f"{pad}{item.name} = Math.max({expression(item.lower)}, Math.min({item.name}, {expression(item.upper)}));")
        elif isinstance(item, Show):
            lines.append(f"{pad}System.out.println({expression(item.value)});")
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
            lines.append(f"{pad}for (int _ponkRepeat = 0; _ponkRepeat < {expression(item.count)}; _ponkRepeat++) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, RangeLoop):
            lines.append(f"{pad}for (long {item.variable} = {expression(item.start)}; {item.variable} <= {expression(item.end)}; {item.variable}++) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, ForEach):
            lines.append(f"{pad}for (var {item.variable} : {expression(item.collection)}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    ;"])
            lines.append(pad + "}")
        elif isinstance(item, FunctionDef):
            types = item.parameter_types or [""] * len(item.parameters)
            parameter_types = {
                parameter: _java_type(ponk_type)
                for parameter, ponk_type in zip(item.parameters, types)
            }
            return_type = _infer_return_type(item.body, parameter_types)
            params = ", ".join(
                f"{parameter_types.get(parameter, 'Object')} {parameter}"
                for parameter in item.parameters
            )
            lines.append(f"{pad}static {return_type} {item.name}({params}) {{")
            lines.extend(_block(item.body, depth + 1) or [pad + "    return null;"])
            lines.append(pad + "}")
        elif isinstance(item, Return):
            lines.append(f"{pad}return {expression(item.value)};" if item.value else f"{pad}return null;")
        elif isinstance(item, Break):
            lines.append(f"{pad}break;")
        elif isinstance(item, Continue):
            lines.append(f"{pad}continue;")
        elif isinstance(item, ListCreate):
            lines.append(f"{pad}var {item.name} = new java.util.ArrayList<>(java.util.Arrays.asList({', '.join(expression(i) for i in item.items)}));")
    return lines


def generate(program: Program) -> str:
    method_nodes = [item for item in program.statements if isinstance(item, FunctionDef)]
    function_lines = []
    for function in method_nodes:
        function_lines.extend(_block([function], 1))
    main_lines = _block([item for item in program.statements if not isinstance(item, FunctionDef)], 2)
    return (
        "import java.util.*;\n\npublic class Main {\n"
        "    static int ponkLength(Object value) {\n"
        "        if (value instanceof Collection<?> items) return items.size();\n"
        "        if (value instanceof String text) return text.length();\n"
        "        throw new IllegalArgumentException(\"Value has no length\");\n"
        "    }\n\n"
        + ("\n".join(function_lines) + "\n\n" if function_lines else "")
        + "    public static void main(String[] args) {\n"
        + ("\n".join(main_lines) if main_lines else "        ")
        + "\n    }\n}\n"
    )


generate_java = generate
