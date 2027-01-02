"""Semantic analysis and type checking for OMEGA-Lang.

Runs over a parsed :class:`~omega.lang.syntax.Program` in two passes: first
all function signatures are collected (so recursion and forward calls
resolve), then every function body is checked against a scoped symbol
table. The result carries inferred types for every expression node via
:meth:`AnalysisResult.type_of`, which phase 3 will consume when emitting
bytecode.

Semantic diagnostics use the reserved OME3xxx range:
- ``OME3001``  use of an undeclared identifier
- ``OME3002``  duplicate declaration in the same scope
- ``OME3003``  assignment to an immutable ``let`` binding
- ``OME3004``  type mismatch (initialisers, assignments, returns)
- ``OME3005``  condition of ``if``/``while`` is not ``bool``
- ``OME3006``  non-``unit`` function can return without a value
- ``OME3007``  call arity or argument-type mismatch
- ``OME3008``  operator applied to operands of the wrong type
- ``OME3009``  unknown type name in an annotation
- ``OME3010``  ``break``/``continue`` outside a loop
- ``OME3011``  call to an undeclared function
- ``OME3012``  calling something that is not a function
- ``OME3013``  declared binding is never used (warning)
- ``OME3014``  program lacks a ``main()`` entry point
"""

from __future__ import annotations

from dataclasses import dataclass, field

from omega.core.diagnostics import DiagnosticCollector, SourceLocation
from omega.lang.syntax import (
    AssignStmt,
    BinaryExpr,
    Block,
    BlockStmt,
    BoolLiteral,
    BreakStmt,
    CallExpr,
    ContinueStmt,
    ExprStmt,
    Expression,
    Function,
    Identifier,
    IfStmt,
    IntLiteral,
    LetStmt,
    Program,
    ReturnStmt,
    Statement,
    StringLiteral,
    UnaryExpr,
    VarStmt,
    WhileStmt,
)

class Type:
    """A named OMEGA-Lang type. Instances are singletons."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Type({self.name})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Type) and other.name == self.name

    def __hash__(self) -> int:
        return hash(self.name)

INT = Type("int")
BOOL = Type("bool")
STRING = Type("string")
UNIT = Type("unit")

NAMED_TYPES: dict[str, Type] = {
    INT.name: INT,
    BOOL.name: BOOL,
    STRING.name: STRING,
    UNIT.name: UNIT,
}

_INT_BINARY = frozenset({"+", "-", "*", "/", "%"})
_RELATIONAL = frozenset({"<", "<=", ">", ">="})

@dataclass(frozen=True, slots=True)


class FunctionSignature:
    """Signature of one declared function."""

    name: str
    param_names: tuple[str, ...]
    param_types: tuple[Type, ...]
    return_type: Type
    location: SourceLocation

@dataclass(slots=True)


class Binding:
    """One declared name inside a function body."""

    name: str
    declared_type: Type
    mutable: bool
    location: SourceLocation
    used: bool = False

@dataclass(slots=True)


class AnalysisResult:
    """Outcome of semantic analysis."""

    functions: dict[str, FunctionSignature] = field(default_factory=dict)
    expression_types: dict[int, Type] = field(default_factory=dict)

    def type_of(self, node: Expression) -> Type | None:
        """The static type computed for ``node``, if it was well typed."""
        return self.expression_types.get(id(node))

class SemanticAnalyser:
    """Scope-aware checker producing types and semantic diagnostics."""

    def __init__(self, collector: DiagnosticCollector | None = None) -> None:
        self.collector = collector if collector is not None else DiagnosticCollector()
        self.result = AnalysisResult()
        self.scopes: list[dict[str, Binding]] = []
        self.loop_depth = 0
        self.current_function: FunctionSignature | None = None

    def analyse(self, program: Program) -> AnalysisResult:
        self._collect_signatures(program)
        if "main" not in self.result.functions:
            self.collector.emit(
                "OME3014",
                "program has no 'main' function to serve as entry point",
                location=program.location,
            )
        for function in program.functions:
            self._analyse_function(function)
        return self.result

    def _collect_signatures(self, program: Program) -> None:
        for function in program.functions:
            if function.name in self.result.functions:
                first = self.result.functions[function.name]
                self._error(
                    "OME3002",
                    f"function {function.name!r} is declared twice "
                    f"(first declared at line {first.location.line})",
                    function.location,
                    span=len(function.name),
                )
                continue
            param_types: list[Type] = []
            valid = True
            for param in function.params:
                param_type = self._resolve_type(param.type_name, param.location)
                if param_type is None:
                    valid = False
                    continue
                param_types.append(param_type)
            return_type = UNIT
            if function.return_type is not None:
                resolved = self._resolve_type(function.return_type, function.location)
                if resolved is None:
                    valid = False
                else:
                    return_type = resolved
            if not valid:
                continue
            self.result.functions[function.name] = FunctionSignature(
                name=function.name,
                param_names=tuple(param.name for param in function.params),
                param_types=tuple(param_types),
                return_type=return_type,
                location=function.location,
            )

    def _analyse_function(self, function: Function) -> None:
        signature = self.result.functions.get(function.name)
        if signature is None:
            return
        self.current_function = signature
        self.scopes = [{}]
        for name, param_type in zip(signature.param_names, signature.param_types):
            binding = Binding(name, param_type, mutable=False, location=function.location)
            self.scopes[0][name] = binding
        self._analyse_block(function.body)
        for binding in self.scopes[0].values():
            if not binding.used:
                self.collector.warning(
                    "OME3013",
                    f"binding {binding.name!r} is never used",
                    location=binding.location,
                )
        self.scopes = []
        self.current_function = None
        if signature.return_type != UNIT and not always_returns(function.body):
            self.collector.emit(
                "OME3006",
                f"function {function.name!r} can finish without returning "
                f"a {signature.return_type.name} value",
                location=function.location,
                span=len(function.name),
            )

    def _analyse_block(self, block: Block) -> None:
        self.scopes.append({})
        for statement in block.statements:
            self._analyse_statement(statement)
        for binding in self.scopes.pop().values():
            if not binding.used:
                self.collector.warning(
                    "OME3013",
                    f"binding {binding.name!r} is never used",
                    location=binding.location,
                )

    def _analyse_statement(self, statement: Statement) -> None:
        if isinstance(statement, LetStmt):
            value_type = self._type_expression(statement.value)
            if value_type is None:
                return
            self._declare(statement.name, value_type, statement.location, mutable=False)
        elif isinstance(statement, VarStmt):
            declared = None
            annotation_valid = True
            if statement.declared_type is not None:
                declared = self._resolve_type(statement.declared_type, statement.location)
                annotation_valid = declared is not None
            value_type = self._type_expression(statement.value)
            if value_type is None or not annotation_valid:
                return
            if declared is not None and declared != value_type:
                self._error(
                    "OME3004",
                    f"var {statement.name!r} is declared as {declared.name} "
                    f"but initialised with {value_type.name}",
                    statement.location,
                    span=len(statement.name),
                )
                return
            self._declare(
                statement.name,
                declared if declared is not None else value_type,
                statement.location,
                mutable=True,
            )
        elif isinstance(statement, AssignStmt):
            binding = self._lookup(statement.name)
            if binding is None:
                self._error(
                    "OME3001",
                    f"assignment to undeclared identifier {statement.name!r}",
                    statement.location,
                    span=len(statement.name),
                )
                self._type_expression(statement.value)
                return
            binding.used = True
            value_type = self._type_expression(statement.value)
            if value_type is None:
                return
            if not binding.mutable:
                self._error(
                    "OME3003",
                    f"cannot assign to {statement.name!r}: declared with 'let' and immutable",
                    statement.location,
                    span=len(statement.name),
                )
                return
            if value_type != binding.declared_type:
                self._error(
                    "OME3004",
                    f"assignment to {statement.name!r} expects {binding.declared_type.name} "
                    f"but found {value_type.name}",
                    statement.location,
                    span=len(statement.name),
                )
        elif isinstance(statement, IfStmt):
            condition_type = self._type_expression(statement.condition)
            if condition_type is not None and condition_type != BOOL:
                self._error(
                    "OME3005",
                    f"'if' condition must be bool, found {condition_type.name}",
                    statement.condition.location,
                )
            self._analyse_block(statement.then_block)
            if statement.else_branch is not None:
                self._analyse_statement(statement.else_branch)
        elif isinstance(statement, WhileStmt):
            condition_type = self._type_expression(statement.condition)
            if condition_type is not None and condition_type != BOOL:
                self._error(
                    "OME3005",
                    f"'while' condition must be bool, found {condition_type.name}",
                    statement.condition.location,
                )
            self.loop_depth += 1
            try:
                self._analyse_block(statement.body)
            finally:
                self.loop_depth -= 1
        elif isinstance(statement, ReturnStmt):
            self._analyse_return(statement)
        elif isinstance(statement, (BreakStmt, ContinueStmt)):
            if self.loop_depth == 0:
                self._error(
                    "OME3010",
                    f"'{type(statement).__name__.removesuffix('Stmt')}' outside of a loop",
                    statement.location,
                )
        elif isinstance(statement, ExprStmt):
            self._type_expression(statement.expression)
        elif isinstance(statement, BlockStmt):
            self._analyse_block(statement.block)

    def _analyse_return(self, statement: ReturnStmt) -> None:
        signature = self.current_function
        expected = UNIT if signature is None else signature.return_type
        if statement.value is None:
            if expected != UNIT:
                self._error(
                    "OME3004",
                    f"function returns {expected.name} but this return carries no value",
                    statement.location,
                )
            return
        value_type = self._type_expression(statement.value)
        if value_type is None:
            return
        if value_type != expected:
            self._error(
                "OME3004",
                f"function returns {expected.name} but this return yields {value_type.name}",
                statement.location,
            )

    def _type_expression(self, expression: Expression) -> Type | None:
        if isinstance(expression, IntLiteral):
            return self._record(expression, INT)
        if isinstance(expression, BoolLiteral):
            return self._record(expression, BOOL)
        if isinstance(expression, StringLiteral):
            return self._record(expression, STRING)
        if isinstance(expression, Identifier):
            binding = self._lookup(expression.name)
            if binding is None:
                self._error(
                    "OME3001",
                    f"use of undeclared identifier {expression.name!r}",
                    expression.location,
                    span=len(expression.name),
                )
                return None
            binding.used = True
            return self._record(expression, binding.declared_type)
        if isinstance(expression, UnaryExpr):
            operand = self._type_expression(expression.operand)
            if operand is None:
                return None
            expected = BOOL if expression.operator == "not" else INT
            if operand != expected:
                self._error(
                    "OME3008",
                    f"unary {expression.operator!r} expects {expected.name}, "
                    f"found {operand.name}",
                    expression.location,
                )
                return None
            return self._record(expression, expected)
        if isinstance(expression, BinaryExpr):
            return self._type_binary(expression)
        if isinstance(expression, CallExpr):
            return self._type_call(expression)
        self.collector.fatal("OME1001", f"unknown expression node {type(expression).__name__}")
        return None

    def _type_binary(self, expression: BinaryExpr) -> Type | None:
        left = self._type_expression(expression.left)
        right = self._type_expression(expression.right)
        if left is None or right is None:
            return None
        operator = expression.operator
        if operator in _INT_BINARY:
            if left == INT and right == INT:
                return self._record(expression, INT)
            expected = "int"
        elif operator in _RELATIONAL:
            if left == INT and right == INT:
                return self._record(expression, BOOL)
            expected = "int"
        elif operator in {"==", "!="}:
            if left == right:
                return self._record(expression, BOOL)
            expected = "the same type on both sides"
        elif operator in {"and", "or"}:
            if left == BOOL and right == BOOL:
                return self._record(expression, BOOL)
            expected = "bool"
        else:  # pragma: no cover
            self.collector.fatal("OME1001", f"unknown operator {operator!r}")
            return None
        self._error(
            "OME3008",
            f"operator {operator!r} expects {expected}; found {left.name} and {right.name}",
            expression.location,
        )
        return None

    def _type_call(self, expression: CallExpr) -> Type | None:
        signature = self.result.functions.get(expression.callee.name)
        binding = self._lookup(expression.callee.name)
        if signature is None:
            if binding is not None:
                self._error(
                    "OME3012",
                    f"{expression.callee.name!r} is a variable, not a function",
                    expression.location,
                    span=len(expression.callee.name),
                )
                binding.used = True
                return None
            self._error(
                "OME3011",
                f"call to undeclared function {expression.callee.name!r}",
                expression.location,
                span=len(expression.callee.name),
            )
            for argument in expression.arguments:
                self._type_expression(argument)
            return None
        argument_types = [self._type_expression(a) for a in expression.arguments]
        expected = signature.param_types
        if len(argument_types) != len(expected) or any(t is None for t in argument_types):
            if any(t is None for t in argument_types):
                return None
            self._error(
                "OME3007",
                f"function {signature.name!r} takes {len(expected)} argument(s), "
                f"got {len(argument_types)}",
                expression.location,
                span=len(expression.callee.name),
            )
            return None
        for position, (argument_type, parameter_type) in enumerate(zip(argument_types, expected)):
            if argument_type != parameter_type:
                self._error(
                    "OME3007",
                    f"argument {position + 1} of {signature.name!r} expects "
                    f"{parameter_type.name}, found {argument_type.name}",
                    expression.arguments[position].location,
                )
                return None
        return self._record(expression, signature.return_type)

    def _declare(
        self, name: str, declared_type: Type, location: SourceLocation, *, mutable: bool
    ) -> None:
        scope = self.scopes[-1]
        if name in scope:
            self._error(
                "OME3002",
                f"identifier {name!r} is already declared in this scope",
                location,
                span=len(name),
            )
            return
        scope[name] = Binding(name, declared_type, mutable=mutable, location=location)

    def _lookup(self, name: str) -> Binding | None:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def _resolve_type(self, name: str, location: SourceLocation) -> Type | None:
        resolved = NAMED_TYPES.get(name)
        if resolved is None:
            self._error(
                "OME3009",
                f"unknown type {name!r}; expected one of {sorted(NAMED_TYPES)}",
                location,
                span=len(name),
            )
            return None
        return resolved

    def _record(self, expression: Expression, resolved: Type) -> Type:
        self.result.expression_types[id(expression)] = resolved
        return resolved

    def _error(self, code: str, message: str, location: SourceLocation, span: int = 1) -> None:
        self.collector.emit(code, message, location=location, span=max(1, span))

def analyse(
    program: Program, collector: DiagnosticCollector | None = None
) -> tuple[AnalysisResult, DiagnosticCollector]:
    analyser = SemanticAnalyser(collector)
    return analyser.analyse(program), analyser.collector

def always_returns(block: Block) -> bool:
    for statement in block.statements:
        if isinstance(statement, ReturnStmt):
            return True
        if isinstance(statement, BlockStmt) and always_returns(statement.block):
            return True
        if isinstance(statement, IfStmt):
            if statement.else_branch is None:
                continue
            else_block = statement.else_branch.block
            if always_returns(statement.then_block) and always_returns(else_block):
                return True
    return False
