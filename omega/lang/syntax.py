"""Abstract syntax tree for OMEGA-Lang.

Nodes are immutable and location-carrying. Two facilities exist on top of
the plain tree:

- ``key()`` gives every node a structural identity that ignores locations,
  so tests and the property harness can compare parsed trees without
  caring where they were parsed from.
- ``render()`` pretty-prints a node back to valid OMEGA-Lang source; the
  round trip ``parse(render(tree))`` preserves structure, which the test
  suite verifies as a property.
"""

from __future__ import annotations

from collections.abc import Iterable

from omega.core.diagnostics import SourceLocation

class Node:
    """Base class of every AST node."""

    __slots__ = ("location",)

    def __init__(self, location: SourceLocation) -> None:
        self.location = location

    def key(self) -> tuple:
        """Location-independent structural identity."""
        raise NotImplementedError

    def render(self, indent: int = 0) -> str:
        """Render this node as readable OMEGA-Lang source."""
        raise NotImplementedError

class Expression(Node):
    __slots__ = ()

class Statement(Node):
    __slots__ = ()

class IntLiteral(Expression):
    __slots__ = ("value",)

    def __init__(self, value: int, location: SourceLocation) -> None:
        super().__init__(location)
        self.value = value

    def key(self) -> tuple:
        return ("int", self.value)

    def render(self, indent: int = 0) -> str:
        return str(self.value)

class BoolLiteral(Expression):
    __slots__ = ("value",)

    def __init__(self, value: bool, location: SourceLocation) -> None:
        super().__init__(location)
        self.value = value

    def key(self) -> tuple:
        return ("bool", self.value)

    def render(self, indent: int = 0) -> str:
        return "true" if self.value else "false"

class StringLiteral(Expression):
    __slots__ = ("value",)

    def __init__(self, value: str, location: SourceLocation) -> None:
        super().__init__(location)
        self.value = value

    def key(self) -> tuple:
        return ("string", self.value)

    def render(self, indent: int = 0) -> str:
        escaped = self.value.replace("\\", "\\\\").replace('"', '\\"')
        escaped = escaped.replace("\n", "\\n").replace("\t", "\\t")
        return f'"{escaped}"'

class Identifier(Expression):
    __slots__ = ("name",)

    def __init__(self, name: str, location: SourceLocation) -> None:
        super().__init__(location)
        self.name = name

    def key(self) -> tuple:
        return ("name", self.name)

    def render(self, indent: int = 0) -> str:
        return self.name

class UnaryExpr(Expression):
    __slots__ = ("operator", "operand")

    def __init__(self, operator: str, operand: Expression, location: SourceLocation) -> None:
        super().__init__(location)
        self.operator = operator
        self.operand = operand

    def key(self) -> tuple:
        return ("unary", self.operator, self.operand.key())

    def render(self, indent: int = 0) -> str:
        if self.operator == "not":
            return f"(not {self.operand.render()})"
        return f"(- {self.operand.render()})"

class BinaryExpr(Expression):
    __slots__ = ("operator", "left", "right")

    def __init__(
        self,
        operator: str,
        left: Expression,
        right: Expression,
        location: SourceLocation,
    ) -> None:
        super().__init__(location)
        self.operator = operator
        self.left = left
        self.right = right

    def key(self) -> tuple:
        return ("binary", self.operator, self.left.key(), self.right.key())

    def render(self, indent: int = 0) -> str:
        return f"({self.left.render()} {self.operator} {self.right.render()})"

class CallExpr(Expression):
    __slots__ = ("callee", "arguments")

    def __init__(self, callee: Identifier, arguments: tuple[Expression, ...], location: SourceLocation) -> None:
        super().__init__(location)
        self.callee = callee
        self.arguments = arguments

    def key(self) -> tuple:
        return ("call", self.callee.key(), tuple(argument.key() for argument in self.arguments))

    def render(self, indent: int = 0) -> str:
        rendered = ", ".join(argument.render() for argument in self.arguments)
        return f"{self.callee.render()}({rendered})"

class LetStmt(Statement):
    __slots__ = ("name", "value")

    def __init__(self, name: str, value: Expression, location: SourceLocation) -> None:
        super().__init__(location)
        self.name = name
        self.value = value

    def key(self) -> tuple:
        return ("let", self.name, self.value.key())

    def render(self, indent: int = 0) -> str:
        pad = "    " * indent
        return f"{pad}let {self.name} = {self.value.render()};"

class VarStmt(Statement):
    __slots__ = ("name", "declared_type", "value")

    def __init__(
        self,
        name: str,
        declared_type: str | None,
        value: Expression,
        location: SourceLocation,
    ) -> None:
        super().__init__(location)
        self.name = name
        self.declared_type = declared_type
        self.value = value

    def key(self) -> tuple:
        return ("var", self.name, self.declared_type, self.value.key())

    def render(self, indent: int = 0) -> str:
        annotation = f": {self.declared_type}" if self.declared_type is not None else ""
        pad = "    " * indent
        return f"{pad}var {self.name}{annotation} = {self.value.render()};"

class AssignStmt(Statement):
    __slots__ = ("name", "value")

    def __init__(self, name: str, value: Expression, location: SourceLocation) -> None:
        super().__init__(location)
        self.name = name
        self.value = value

    def key(self) -> tuple:
        return ("assign", self.name, self.value.key())

    def render(self, indent: int = 0) -> str:
        pad = "    " * indent
        return f"{pad}{self.name} = {self.value.render()};"

class IfStmt(Statement):
    __slots__ = ("condition", "then_block", "else_branch")

    def __init__(
        self,
        condition: Expression,
        then_block: "Block",
        else_branch: "BlockStmt | None",
        location: SourceLocation,
    ) -> None:
        super().__init__(location)
        self.condition = condition
        self.then_block = then_block
        self.else_branch = else_branch

    def key(self) -> tuple:
        else_key = self.else_branch.key() if self.else_branch is not None else None
        return ("if", self.condition.key(), self.then_block.key(), else_key)

    def render(self, indent: int = 0) -> str:
        pad = "    " * indent
        lines = [f"{pad}if {self.condition.render()} {{"]
        lines.append(self.then_block.render(indent + 1))
        if self.else_branch is not None:
            lines.append(f"{pad}}} else {{")
            lines.append(self.else_branch.block.render(indent + 1))
            lines.append(f"{pad}}}")
        else:
            lines.append(f"{pad}}}")
        return "\n".join(lines)

class WhileStmt(Statement):
    __slots__ = ("condition", "body")

    def __init__(self, condition: Expression, body: "Block", location: SourceLocation) -> None:
        super().__init__(location)
        self.condition = condition
        self.body = body

    def key(self) -> tuple:
        return ("while", self.condition.key(), self.body.key())

    def render(self, indent: int = 0) -> str:
        pad = "    " * indent
        lines = [f"{pad}while {self.condition.render()} {{"]
        lines.append(self.body.render(indent + 1))
        lines.append(f"{pad}}}")
        return "\n".join(lines)

class ReturnStmt(Statement):
    __slots__ = ("value",)

    def __init__(self, value: Expression | None, location: SourceLocation) -> None:
        super().__init__(location)
        self.value = value

    def key(self) -> tuple:
        return ("return", self.value.key() if self.value is not None else None)

    def render(self, indent: int = 0) -> str:
        pad = "    " * indent
        if self.value is None:
            return f"{pad}return;"
        return f"{pad}return {self.value.render()};"

class BreakStmt(Statement):
    __slots__ = ()

    def key(self) -> tuple:
        return ("break",)

    def render(self, indent: int = 0) -> str:
        return f"{'    ' * indent}break;"

class ContinueStmt(Statement):
    __slots__ = ()

    def key(self) -> tuple:
        return ("continue",)

    def render(self, indent: int = 0) -> str:
        return f"{'    ' * indent}continue;"

class ExprStmt(Statement):
    __slots__ = ("expression",)

    def __init__(self, expression: Expression, location: SourceLocation) -> None:
        super().__init__(location)
        self.expression = expression

    def key(self) -> tuple:
        return ("expr", self.expression.key())

    def render(self, indent: int = 0) -> str:
        pad = "    " * indent
        return f"{pad}{self.expression.render()};"

class BlockStmt(Statement):
    __slots__ = ("block",)

    def __init__(self, block: "Block", location: SourceLocation) -> None:
        super().__init__(location)
        self.block = block

    def key(self) -> tuple:
        return ("block", self.block.key())

    def render(self, indent: int = 0) -> str:
        pad = "    " * indent
        lines = [f"{pad}{{"]
        lines.append(self.block.render(indent + 1))
        lines.append(f"{pad}}}")
        return "\n".join(lines)

class Block(Node):
    __slots__ = ("statements",)

    def __init__(self, statements: tuple[Statement, ...], location: SourceLocation) -> None:
        super().__init__(location)
        self.statements = statements

    def key(self) -> tuple:
        return ("block", tuple(statement.key() for statement in self.statements))

    def render(self, indent: int = 0) -> str:
        lines = [statement.render(indent) for statement in self.statements]
        return "\n".join(lines) if lines else ""

class Param(Node):
    __slots__ = ("name", "type_name")

    def __init__(self, name: str, type_name: str, location: SourceLocation) -> None:
        super().__init__(location)
        self.name = name
        self.type_name = type_name

    def key(self) -> tuple:
        return (self.name, self.type_name)

    def render(self, indent: int = 0) -> str:
        return f"{self.name}: {self.type_name}"

class Function(Node):
    __slots__ = ("name", "params", "return_type", "body")

    def __init__(
        self,
        name: str,
        params: tuple[Param, ...],
        return_type: str | None,
        body: Block,
        location: SourceLocation,
    ) -> None:
        super().__init__(location)
        self.name = name
        self.params = params
        self.return_type = return_type
        self.body = body

    def key(self) -> tuple:
        return (
            "func",
            self.name,
            tuple(param.key() for param in self.params),
            self.return_type,
            self.body.key(),
        )

    def render(self, indent: int = 0) -> str:
        params = ", ".join(param.render() for param in self.params)
        signature = f"func {self.name}({params})"
        if self.return_type is not None:
            signature += f" -> {self.return_type}"
        lines = [f"{signature} {{"]
        lines.append(self.body.render(indent + 1))
        lines.append("}")
        return "\n".join(lines)

class Program(Node):
    __slots__ = ("functions",)

    def __init__(self, functions: tuple[Function, ...], location: SourceLocation) -> None:
        super().__init__(location)
        self.functions = functions

    def key(self) -> tuple:
        return ("program", tuple(function.key() for function in self.functions))

    def render(self, indent: int = 0) -> str:
        blocks = [function.render(indent) for function in self.functions]
        return "\n".join(blocks) if blocks else ""

    def count_statements(self) -> int:
        """Total number of statements across all function bodies."""
        return sum(
            1
            for node in walk(self)
            if isinstance(
                node,
                (
                    LetStmt,
                    VarStmt,
                    AssignStmt,
                    IfStmt,
                    WhileStmt,
                    ReturnStmt,
                    BreakStmt,
                    ContinueStmt,
                    ExprStmt,
                    BlockStmt,
                ),
            )
        )

def walk(node: Node) -> Iterable[Node]:
    """Yield ``node`` and every node reachable beneath it, pre-order."""
    yield node
    stack: list[Node] = list(_children(node))
    while stack:
        current = stack.pop(0)
        yield current
        stack = list(_children(current)) + stack

def _children(node: Node) -> tuple[Node, ...]:
    if isinstance(node, Program):
        return node.functions
    if isinstance(node, Function):
        return (node.body,)
    if isinstance(node, Block):
        return node.statements
    if isinstance(node, IfStmt):
        children: list[Node] = [node.condition, node.then_block]
        if node.else_branch is not None:
            children.append(node.else_branch)
        return tuple(children)
    if isinstance(node, WhileStmt):
        return (node.condition, node.body)
    if isinstance(node, (LetStmt, VarStmt, AssignStmt)):
        return (node.value,)
    if isinstance(node, ReturnStmt):
        return (node.value,) if node.value is not None else ()
    if isinstance(node, ExprStmt):
        return (node.expression,)
    if isinstance(node, BlockStmt):
        return (node.block,)
    if isinstance(node, UnaryExpr):
        return (node.operand,)
    if isinstance(node, BinaryExpr):
        return (node.left, node.right)
    if isinstance(node, CallExpr):
        return (node.callee, *node.arguments)
    return ()
