"""Typed syntax tree nodes for the Ponk language."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias


@dataclass(frozen=True)
class SourceLocation:
    line: int
    column: int = 1


@dataclass
class Node:
    location: SourceLocation


@dataclass
class Expr(Node):
    pass


@dataclass
class Literal(Expr):
    value: object


@dataclass
class Name(Expr):
    identifier: str


@dataclass
class StringTemplate(Expr):
    value: str


@dataclass
class Unary(Expr):
    operator: str
    operand: Expr


@dataclass
class Binary(Expr):
    left: Expr
    operator: str
    right: Expr


@dataclass
class Call(Expr):
    callee: Expr
    arguments: list[Expr] = field(default_factory=list)


@dataclass
class ListLiteral(Expr):
    items: list[Expr] = field(default_factory=list)


@dataclass
class Index(Expr):
    collection: Expr
    index: Expr


@dataclass
class Statement(Node):
    pass


@dataclass
class Let(Statement):
    name: str
    value: Expr
    declared_type: str | None = None


@dataclass
class Assign(Statement):
    name: str
    value: Expr


@dataclass
class IndexAssign(Statement):
    collection: str
    index: Expr
    value: Expr


@dataclass
class Mutate(Statement):
    name: str
    operator: str
    value: Expr


@dataclass
class Clamp(Statement):
    name: str
    lower: Expr
    upper: Expr


@dataclass
class Show(Statement):
    value: Expr


@dataclass
class IfBranch(Node):
    condition: Expr | None
    body: list[Statement]


@dataclass
class If(Statement):
    branches: list[IfBranch]


@dataclass
class While(Statement):
    condition: Expr
    body: list[Statement]


@dataclass
class Repeat(Statement):
    count: Expr
    body: list[Statement]


@dataclass
class RangeLoop(Statement):
    variable: str
    start: Expr
    end: Expr
    body: list[Statement]


@dataclass
class ForEach(Statement):
    variable: str
    collection: Expr
    body: list[Statement]


@dataclass
class FunctionDef(Statement):
    name: str
    parameters: list[str]
    body: list[Statement]
    parameter_types: list[str] = field(default_factory=list)


@dataclass
class Return(Statement):
    value: Expr | None = None


@dataclass
class Break(Statement):
    pass


@dataclass
class Continue(Statement):
    pass


@dataclass
class ListCreate(Statement):
    name: str
    items: list[Expr]


@dataclass
class ModuleImport(Statement):
    name: str


@dataclass
class Program(Node):
    statements: list[Statement] = field(default_factory=list)


Expression: TypeAlias = (
    Literal | Name | StringTemplate | Unary | Binary | Call | ListLiteral | Index
)
