"""HTML5 and JavaScript generator for the supported Ponk language core."""

from __future__ import annotations

import json

from src.ast_nodes import (
    Assign, Binary, Break, Call, Clamp, Continue, Expr, ForEach, FunctionDef,
    If, Index, IndexAssign, Let, ListCreate, ListLiteral, Literal, Mutate, Name, Program,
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
            parts.append(node.value[cursor:match.start()].replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${").replace("<", "\\x3c"))
            parts.append("${" + "_".join(match.group(1).lower().split()) + "}")
            cursor = match.end()
        parts.append(node.value[cursor:].replace("\\", "\\\\").replace("`", "\\`").replace("${", "\\${").replace("<", "\\x3c"))
        return "`" + "".join(parts) + "`"
    if isinstance(node, Unary):
        return f"(!{expression(node.operand)})" if node.operator == "not" else f"(-{expression(node.operand)})"
    if isinstance(node, Binary):
        return f"({expression(node.left)} { {'and': '&&', 'or': '||'}.get(node.operator, node.operator) } {expression(node.right)})"
    if isinstance(node, Call):
        if isinstance(node.callee, Name) and node.callee.identifier in {"length", "len"}:
            callee = "ponkLength"
        elif isinstance(node.callee, Name) and node.callee.identifier in {"sqrt", "square_root"}:
            callee = "Math.sqrt"
        else:
            callee = expression(node.callee)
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
        elif isinstance(item, IndexAssign):
            lines.append(
                f"{pad}{item.collection}[({expression(item.index)}) - 1] = "
                f"{expression(item.value)};"
            )
            lines.append(f"{pad}ponkRefreshBoard({item.collection});")
        elif isinstance(item, Mutate):
            lines.append(f"{pad}{item.name} {item.operator}= {expression(item.value)};")
        elif isinstance(item, Clamp):
            lines.append(f"{pad}{item.name} = Math.max({expression(item.lower)}, Math.min({item.name}, {expression(item.upper)}));")
        elif isinstance(item, Show):
            if (
                isinstance(item.value, Call)
                and isinstance(item.value.callee, Name)
                and item.value.callee.identifier == "on_click"
            ):
                lines.append(f"{pad}ponkOnClick({expression(item.value.arguments[0])});")
            elif (
                isinstance(item.value, Call)
                and isinstance(item.value.callee, Name)
                and item.value.callee.identifier == "render_board"
            ):
                lines.append(f"{pad}ponkRenderBoard({expression(item.value.arguments[0])});")
            elif (
                isinstance(item.value, Call)
                and isinstance(item.value.callee, Name)
                and item.value.callee.identifier == "on_board_click"
            ):
                lines.append(f"{pad}ponkOnBoardClick({expression(item.value.arguments[0])});")
            else:
                lines.append(f"{pad}ponkShow({expression(item.value)});")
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
        "  <title>Ponk website</title>\n"
        "  <style>\n"
        "    :root { color-scheme: light; font-family: system-ui, sans-serif; color: #172033; background: #f3f5fa; }\n"
        "    body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 2rem; }\n"
        "    main { width: min(100%, 760px); padding: clamp(1.5rem, 5vw, 3rem); background: white; border: 1px solid #e3e7ef; border-radius: 1rem; box-shadow: 0 1rem 3rem #17203312; }\n"
        "    main p { margin: 0 0 1rem; color: #596579; line-height: 1.7; font-size: 1.05rem; }\n"
        "    main p:first-child { margin-bottom: 1.25rem; color: #172033; font-size: clamp(2rem, 6vw, 3.25rem); font-weight: 750; line-height: 1.1; letter-spacing: -.04em; }\n"
        "    main p:last-child { margin-bottom: 0; }\n"
        "    .ponk-action { margin-top: 1.25rem; padding: .8rem 1.2rem; border: 0; border-radius: .6rem; color: white; background: #3659e3; font: inherit; font-weight: 700; cursor: pointer; }\n"
        "    .ponk-action:hover { background: #2849cd; }\n"
        "    .ponk-board { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .5rem; width: min(100%, 420px); margin: 1.5rem auto 0; }\n"
        "    .ponk-cell { aspect-ratio: 1; border: 1px solid #d5dbea; border-radius: .75rem; background: #f8faff; color: #172033; font: 700 clamp(2rem, 9vw, 4rem) system-ui, sans-serif; cursor: pointer; }\n"
        "    .ponk-cell:hover:not(:disabled) { border-color: #3659e3; background: #eef2ff; }\n"
        "    .ponk-cell:disabled { color: #3659e3; cursor: default; }\n"
        "  </style>\n</head>\n<body>\n"
        "  <main id=\"app\" aria-live=\"polite\"></main>\n  <script>\n"
        "    const ponkLength = value => value.length;\n"
        "    let ponkBoard = null;\n"
        "    const ponkShow = value => {\n"
        "      const line = document.createElement('p');\n"
        "      line.textContent = String(value);\n"
        "      document.querySelector('#app').append(line);\n"
        "    };\n"
        "    const ponkOnClick = callback => {\n"
        "      let button = document.querySelector('.ponk-action');\n"
        "      if (!button) {\n"
        "        button = document.createElement('button');\n"
        "        button.className = 'ponk-action';\n"
        "        button.type = 'button';\n"
        "        button.textContent = 'Play';\n"
        "        document.querySelector('#app').append(button);\n"
        "      }\n"
        "      button.addEventListener('click', callback);\n"
        "    };\n"
        "    const ponkRenderBoard = board => {\n"
        "      if (!Array.isArray(board) || board.length !== 9) {\n"
        "        ponkShow('A 3 by 3 game board needs exactly 9 cells.');\n"
        "        return;\n"
        "      }\n"
        "      ponkBoard = board;\n"
        "      document.querySelector('.ponk-board')?.remove();\n"
        "      const grid = document.createElement('div');\n"
        "      grid.className = 'ponk-board';\n"
        "      grid.setAttribute('role', 'group');\n"
        "      board.forEach((value, index) => {\n"
        "        const cell = document.createElement('button');\n"
        "        cell.className = 'ponk-cell';\n"
        "        cell.type = 'button';\n"
        "        cell.dataset.cell = String(index);\n"
        "        cell.textContent = String(value);\n"
        "        cell.disabled = Boolean(value);\n"
        "        cell.setAttribute('aria-label', 'Square ' + (index + 1) + (value ? ', ' + value : ', empty'));\n"
        "        grid.append(cell);\n"
        "      });\n"
        "      document.querySelector('#app').append(grid);\n"
        "    };\n"
        "    const ponkRefreshBoard = board => {\n"
        "      if (board !== ponkBoard) return;\n"
        "      document.querySelectorAll('.ponk-cell').forEach((cell, index) => {\n"
        "        const value = board[index];\n"
        "        cell.textContent = String(value);\n"
        "        cell.disabled = Boolean(value);\n"
        "        cell.setAttribute('aria-label', 'Square ' + (index + 1) + (value ? ', ' + value : ', empty'));\n"
        "      });\n"
        "    };\n"
        "    const ponkOnBoardClick = callback => {\n"
        "      const grid = document.querySelector('.ponk-board');\n"
        "      if (!grid) {\n"
        "        ponkShow('Render a game board before adding its click action.');\n"
        "        return;\n"
        "      }\n"
        "      grid.addEventListener('click', event => {\n"
        "        const cell = event.target.closest('.ponk-cell');\n"
        "        if (cell && !cell.disabled) callback(Number(cell.dataset.cell) + 1);\n"
        "      });\n"
        "    };\n"
        + (js + "\n" if js else "")
        + "  </script>\n</body>\n</html>\n"
    )


generate_web = generate
