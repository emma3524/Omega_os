"""Recursive-descent parser for OMEGA-Lang.

The grammar accepted by this parser is the one agreed for phase 2
(OMEGA-Lang summary, mirrored in docs/LEDGER.md):

::

    program   := function*
    function  := 'func' IDENT ('(' params? ')')? ('->' type)? block
    params    := IDENT ':' type (',' IDENT ':' type)*
    block     := '{' statement* '}'
    statement := 'let' IDENT '=' expr ';'
               | 'var' IDENT (':' type)? '=' expr ';'
               | IDENT '=' expr ';'
               | 'if' expr block ('else' (block | 'if' ...))?
               | 'while' expr block
               | 'return' expr? ';'
               | 'break' ';' | 'continue' ';'
               | block
               | expr ';'
    expr      := or-expr with the usual precedence ladder down to
                 literals, identifiers, calls and parenthesised exprs.

Syntactic diagnostics use the OME2xxx front-end range:
- ``OME2101``  unexpected token (general purpose)
- ``OME2102``  statement cannot start with this token (recovery message)
- ``OME2103``  duplicate parameter name in one signature

Recovery: on a statement-level error the parser skips to the next ``;`` or
block delimiter and continues, so one run reports several syntax errors.
The parse result always carries a program tree (possibly empty) plus the
collector that recorded the problems.
"""

from __future__ import annotations

from dataclasses import dataclass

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
    Param,
    Program,
    ReturnStmt,
    Statement,
    StringLiteral,
    UnaryExpr,
    VarStmt,
    WhileStmt,
)
from omega.lang.tokens import Token, TokenKind, tokenize

_BINARY_LEVELS: tuple[tuple[str, ...], ...] = (
    ("or",),
    ("and",),
    ("==", "!="),
    ("<", "<=", ">", ">="),
    ("+", "-"),
    ("*", "/", "%"),
)

_UNARY_OPERATORS = {"-": TokenKind.MINUS, "not": TokenKind.KEYWORD}

@dataclass(frozen=True, slots=True)


class ParseResult:
    """Outcome of a parse: the tree plus the diagnostics collector used."""

    program: Program
    collector: DiagnosticCollector

class Parser:
    """Hand-written recursive-descent parser over a token stream."""

    def __init__(
        self,
        tokens: tuple[Token, ...],
        *,
        source: str,
        collector: DiagnosticCollector,
    ) -> None:
        self.tokens = tokens
        self.source = source
        self.collector = collector
        self.index = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.index]

    def _advance(self) -> Token:
        token = self.tokens[self.index]
        if token.kind is not TokenKind.EOF:
            self.index += 1
        return token

    def _at(self, kind: TokenKind) -> bool:
        return self.current.kind is kind

    def _at_keyword(self, word: str) -> bool:
        return self.current.kind is TokenKind.KEYWORD and self.current.lexeme == word

    def _match(self, kind: TokenKind) -> Token | None:
        if self._at(kind):
            return self._advance()
        return None

    def _match_keyword(self, word: str) -> Token | None:
        if self._at_keyword(word):
            return self._advance()
        return None

    def _expect(self, kind: TokenKind, what: str) -> Token | None:
        if self._at(kind):
            return self._advance()
        self._syntax_error(f"expected {what}", self.current, span=self.current.span)
        return None

    def _expect_keyword(self, word: str) -> Token | None:
        if self._at_keyword(word):
            return self._advance()
        self._syntax_error(f"expected keyword '{word}'", self.current, span=self.current.span)
        return None

    def _expect_ident(self) -> Token | None:
        if self._at(TokenKind.IDENT):
            return self._advance()
        self._syntax_error("expected an identifier", self.current, span=self.current.span)
        return None

    def _syntax_error(self, message: str, token: Token, *, span: int = 1) -> None:
        excerpt = self._line_excerpt(token.location.line)
        self.collector.emit(
            "OME2101",
            f"{message}, found {token.describe()}",
            location=token.location,
            excerpt=excerpt,
            span=max(1, span),
        )

    def _statement_error(self, token: Token) -> None:
        excerpt = self._line_excerpt(token.location.line)
        self.collector.emit(
            "OME2102",
            "statement cannot start here; skipped to next ';' or block boundary",
            location=token.location,
            excerpt=excerpt,
            span=max(1, token.span),
        )

    def _line_excerpt(self, line: int) -> str:
        lines = self.source.split("\n")
        if 1 <= line <= len(lines):
            return lines[line - 1]
        return ""

    def _sync_statement(self) -> None:
        while not self._at(TokenKind.EOF):
            if self._match(TokenKind.SEMI):
                return
            if self.current.kind in {TokenKind.RBRACE, TokenKind.LBRACE}:
                return
            self._advance()

    def parse_program(self) -> Program:
        functions: list[Function] = []
        while not self._at(TokenKind.EOF):
            if self._match_keyword("func"):
                function = self._parse_function_rest()
                if function is not None:
                    functions.append(function)
            else:
                token = self.current
                self._syntax_error("expected 'func' to start a top-level declaration", token)
                self._statement_error(token)
                self._sync_statement()
        return Program(tuple(functions), self.current.location)

    def _parse_function_rest(self) -> Function | None:
        start = self.tokens[self.index - 1].location
        name_token = self._expect_ident()
        if name_token is None:
            self._sync_statement()
            return None
        params: list[Param] = []
        if self._match(TokenKind.LPAREN):
            if not self._at(TokenKind.RPAREN):
                seen: set[str] = set()
                while True:
                    param_token = self._expect_ident()
                    if param_token is None:
                        break
                    if self._expect(TokenKind.COLON, "':' after parameter name") is None:
                        break
                    type_token = self._expect(TokenKind.IDENT, "a type name")
                    if type_token is None:
                        break
                    if param_token.lexeme in seen:
                        excerpt = self._line_excerpt(param_token.location.line)
                        self.collector.emit(
                            "OME2103",
                            f"duplicate parameter name {param_token.lexeme!r}",
                            location=param_token.location,
                            excerpt=excerpt,
                            span=len(param_token.lexeme),
                        )
                    seen.add(param_token.lexeme)
                    params.append(Param(param_token.lexeme, type_token.lexeme, param_token.location))
                    if self._match(TokenKind.COMMA):
                        continue
                    break
            if self._expect(TokenKind.RPAREN, "')' after parameters") is None:
                self._sync_statement()
                return None
        return_type: str | None = None
        if self._match(TokenKind.ARROW):
            type_token = self._expect(TokenKind.IDENT, "a return type name")
            if type_token is None:
                self._sync_statement()
                return None
            return_type = type_token.lexeme
        body = self._parse_block()
        if body is None:
            return None
        return Function(name_token.lexeme, tuple(params), return_type, body, start)

    def _parse_block(self) -> Block | None:
        if self._expect(TokenKind.LBRACE, "'{' to open a block") is None:
            self._sync_statement()
            return None
        statements: list[Statement] = []
        while not self._at(TokenKind.RBRACE):
            if self._at(TokenKind.EOF):
                self._syntax_error("expected '}' before end of input", self.current)
                return Block(tuple(statements), self.current.location)
            statement = self._parse_statement()
            if statement is not None:
                statements.append(statement)
        self._advance()
        return Block(tuple(statements), self.tokens[self.index - 1].location)

    def _parse_statement(self) -> Statement | None:
        token = self.current
        if token.kind is TokenKind.KEYWORD:
            word = token.lexeme
            if word == "let":
                return self._parse_let()
            if word == "var":
                return self._parse_var()
            if word == "if":
                return self._parse_if()
            if word == "while":
                return self._parse_while()
            if word == "return":
                return self._parse_return()
            if word in {"break", "continue"}:
                self._advance()
                self._expect(TokenKind.SEMI, "';' after statement")
                return BreakStmt(token.location) if word == "break" else ContinueStmt(token.location)
        if token.kind is TokenKind.LBRACE:
            block = self._parse_block()
            if block is None:
                return None
            return BlockStmt(block, token.location)
        if token.kind is TokenKind.IDENT and self._next_is(TokenKind.ASSIGN):
            return self._parse_assignment()
        if token.kind is TokenKind.SEMI:
            self._advance()
            return None
        if token.kind in _EXPR_START_TOKENS or (
            token.kind is TokenKind.KEYWORD and token.lexeme in {"true", "false", "not"}
        ):
            expression = self._parse_expression()
            self._expect(TokenKind.SEMI, "';' after expression statement")
            if expression is None:
                return None
            return ExprStmt(expression, token.location)
        self._syntax_error("expected a statement", token)
        self._statement_error(token)
        self._sync_statement()
        return None

    def _next_is(self, kind: TokenKind) -> bool:
        peek = self.tokens[self.index + 1] if self.index + 1 < len(self.tokens) else self.current
        return peek.kind is kind

    def _parse_let(self) -> Statement | None:
        token = self._advance()
        name_token = self._expect_ident()
        if name_token is None:
            self._sync_statement()
            return None
        if self._expect(TokenKind.ASSIGN, "'=' after let name") is None:
            self._sync_statement()
            return None
        value = self._parse_expression()
        self._expect(TokenKind.SEMI, "';' after let statement")
        if value is None:
            return None
        return LetStmt(name_token.lexeme, value, token.location)

    def _parse_var(self) -> Statement | None:
        token = self._advance()
        name_token = self._expect_ident()
        if name_token is None:
            self._sync_statement()
            return None
        declared_type: str | None = None
        if self._match(TokenKind.COLON):
            type_token = self._expect(TokenKind.IDENT, "a type name")
            if type_token is None:
                self._sync_statement()
                return None
            declared_type = type_token.lexeme
        if self._expect(TokenKind.ASSIGN, "'=' after var declaration") is None:
            self._sync_statement()
            return None
        value = self._parse_expression()
        self._expect(TokenKind.SEMI, "';' after var statement")
        if value is None:
            return None
        return VarStmt(name_token.lexeme, declared_type, value, token.location)

    def _parse_assignment(self) -> Statement | None:
        name_token = self._advance()
        self._advance()
        value = self._parse_expression()
        self._expect(TokenKind.SEMI, "';' after assignment")
        if value is None:
            return None
        return AssignStmt(name_token.lexeme, value, name_token.location)

    def _parse_if(self) -> Statement | None:
        token = self._advance()
        condition = self._parse_expression()
        then_block = self._parse_block()
        else_branch: BlockStmt | None = None
        if self._match_keyword("else"):
            if self._at_keyword("if"):
                nested = self._parse_if()
                if nested is not None:
                    else_branch = BlockStmt(Block((nested,), nested.location), nested.location)
            else:
                else_block = self._parse_block()
                if else_block is not None:
                    else_branch = BlockStmt(else_block, else_block.location)
        if condition is None or then_block is None:
            return None
        return IfStmt(condition, then_block, else_branch, token.location)

    def _parse_while(self) -> Statement | None:
        token = self._advance()
        condition = self._parse_expression()
        body = self._parse_block()
        if condition is None or body is None:
            return None
        return WhileStmt(condition, body, token.location)

    def _parse_return(self) -> Statement | None:
        token = self._advance()
        value: Expression | None = None
        if not self._at(TokenKind.SEMI):
            value = self._parse_expression()
        self._expect(TokenKind.SEMI, "';' after return statement")
        return ReturnStmt(value, token.location)

    def _parse_expression(self) -> Expression | None:
        return self._parse_binary(0)

    def _parse_binary(self, level: int) -> Expression | None:
        if level >= len(_BINARY_LEVELS):
            return self._parse_unary()
        operators = _BINARY_LEVELS[level]
        left = self._parse_binary(level + 1)
        if left is None:
            return None
        while True:
            matched = self._match_binary_operator(operators)
            if matched is None:
                return left
            operator_token, operator = matched
            right = self._parse_binary(level + 1)
            if right is None:
                return None
            left = BinaryExpr(operator, left, right, operator_token.location)

    def _match_binary_operator(self, operators: tuple[str, ...]):
        token = self.current
        for operator in operators:
            if operator == "or":
                if self._at_keyword("or"):
                    return self._advance(), "or"
                continue
            if operator == "and":
                if self._at_keyword("and"):
                    return self._advance(), "and"
                continue
            kind = _OPERATOR_TOKENS.get(operator)
            if kind is not None and token.kind is kind:
                return self._advance(), operator
        return None

    def _parse_unary(self) -> Expression | None:
        token = self.current
        if token.kind is TokenKind.MINUS:
            self._advance()
            operand = self._parse_unary()
            if operand is None:
                return None
            return UnaryExpr("-", operand, token.location)
        if self._at_keyword("not"):
            self._advance()
            operand = self._parse_unary()
            if operand is None:
                return None
            return UnaryExpr("not", operand, token.location)
        return self._parse_primary()

    def _parse_primary(self) -> Expression | None:
        token = self.current
        if token.kind is TokenKind.INT:
            self._advance()
            return IntLiteral(int(token.lexeme), token.location)
        if token.kind is TokenKind.STRING:
            self._advance()
            return StringLiteral(str(token.value), token.location)
        if token.kind is TokenKind.KEYWORD and token.lexeme in {"true", "false"}:
            self._advance()
            return BoolLiteral(token.lexeme == "true", token.location)
        if token.kind is TokenKind.IDENT:
            self._advance()
            if self._at(TokenKind.LPAREN):
                self._advance()
                arguments: list[Expression] = []
                if not self._at(TokenKind.RPAREN):
                    while True:
                        argument = self._parse_expression()
                        if argument is None:
                            break
                        arguments.append(argument)
                        if self._match(TokenKind.COMMA):
                            continue
                        break
                self._expect(TokenKind.RPAREN, "')' after arguments")
                return CallExpr(
                    Identifier(token.lexeme, token.location), tuple(arguments), token.location
                )
            return Identifier(token.lexeme, token.location)
        if token.kind is TokenKind.LPAREN:
            self._advance()
            inner = self._parse_expression()
            self._expect(TokenKind.RPAREN, "')' after parenthesised expression")
            return inner
        self._syntax_error("expected an expression", token)
        return None

_OPERATOR_TOKENS: dict[str, TokenKind] = {
    "==": TokenKind.EQ,
    "!=": TokenKind.NEQ,
    "<": TokenKind.LT,
    "<=": TokenKind.LE,
    ">": TokenKind.GT,
    ">=": TokenKind.GE,
    "+": TokenKind.PLUS,
    "-": TokenKind.MINUS,
    "*": TokenKind.STAR,
    "/": TokenKind.SLASH,
    "%": TokenKind.PERCENT,
}

_EXPR_START_TOKENS = frozenset(
    {
        TokenKind.INT,
        TokenKind.STRING,
        TokenKind.LPAREN,
        TokenKind.MINUS,
        TokenKind.IDENT,
    }
)

def parse(
    source: str,
    *,
    filename: str = "<input>",
    collector: DiagnosticCollector | None = None,
) -> ParseResult:
    """Lex and parse ``source`` into a program, reporting to ``collector``."""
    collector = collector if collector is not None else DiagnosticCollector()
    tokens = tokenize(source, filename=filename, collector=collector)
    parser = Parser(tokens, source=source, collector=collector)
    program = parser.parse_program()
    return ParseResult(program=program, collector=collector)
