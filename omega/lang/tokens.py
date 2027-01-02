"""Lexer for OMEGA-Lang.

Produces a flat token stream with exact :class:`SourceLocation` positions so
that every downstream diagnostic renders a caret under the offending
character. Whitespace and ``#`` comments are skipped; skipped characters
still advance the location, so the final EOF token always reports the true
length of the input.

Lexical diagnostics use the OME2xxx range reserved for the front end:
- ``OME2001``  illegal character
- ``OME2002``  unterminated string literal
- ``OME2003``  invalid escape sequence in a string literal
- ``OME2004``  malformed numeric literal
"""

from __future__ import annotations

import enum

from omega.core.diagnostics import DiagnosticCollector, SourceLocation

KEYWORDS: frozenset[str] = frozenset(
    {
        "func",
        "let",
        "var",
        "if",
        "else",
        "while",
        "return",
        "break",
        "continue",
        "true",
        "false",
        "and",
        "or",
        "not",
    }
)

class TokenKind(enum.Enum):
    """Every lexical class OMEGA-Lang distinguishes."""

    IDENT = "identifier"
    INT = "integer literal"
    STRING = "string literal"
    KEYWORD = "keyword"
    PLUS = "'+'"
    MINUS = "'-'"
    STAR = "'*'"
    SLASH = "'/'"
    PERCENT = "'%'"
    ASSIGN = "'='"
    EQ = "'=='"
    NEQ = "'!='"
    LT = "'<'"
    LE = "'<='"
    GT = "'>'"
    GE = "'>='"
    ARROW = "'->'"
    LPAREN = "'('"
    RPAREN = "')'"
    LBRACE = "'{'"
    RBRACE = "'}'"
    COLON = "':'"
    SEMI = "';'"
    COMMA = "','"
    EOF = "end of input"

class Token:
    """A lexed token carrying its source span."""

    __slots__ = ("kind", "lexeme", "value", "location", "span")

    def __init__(
        self,
        kind: TokenKind,
        lexeme: str,
        location: SourceLocation,
        *,
        value: object = None,
        span: int | None = None,
    ) -> None:
        self.kind = kind
        self.lexeme = lexeme
        self.value = value
        self.location = location
        self.span = max(1, span if span is not None else len(lexeme))

    @property
    def keyword(self) -> str | None:
        """The keyword text when this token is a keyword."""
        return self.lexeme if self.kind is TokenKind.KEYWORD else None

    def describe(self) -> str:
        """Human-readable description used in parser diagnostics."""
        if self.kind is TokenKind.EOF:
            return "end of input"
        if self.kind in {TokenKind.IDENT, TokenKind.INT, TokenKind.STRING}:
            return f"{self.kind.value} {self.lexeme!r}"
        return self.kind.value

    def __repr__(self) -> str:  # pragma: no cover
        return f"Token({self.kind.name}, {self.lexeme!r}, {self.location.line}:{self.location.column})"

_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}

class Lexer:
    """Single-pass lexer over one source text.

    Lexical problems are emitted into ``collector`` and lexing continues
    after the offending character, so a single run reports every lexical
    error rather than only the first.
    """

    def __init__(
        self,
        source: str,
        *,
        filename: str = "<input>",
        collector: DiagnosticCollector | None = None,
    ) -> None:
        self.source = source
        self.filename = filename
        self.collector = collector

    def tokenize(self) -> tuple[Token, ...]:
        tokens: list[Token] = []
        index = 0
        location = SourceLocation(filename=self.filename)
        text = self.source
        length = len(text)
        while index < length:
            char = text[index]
            if char in " \t\r\n":
                location = location.advance(char)
                index += 1
                continue
            if char == "#":
                while index < length and text[index] != "\n":
                    location = location.advance(text[index])
                    index += 1
                continue
            start_location = location
            if char.isdigit():
                token, index, location = self._lex_number(text, index, location, start_location)
                tokens.append(token)
                continue
            if char.isalpha() or char == "_":
                token, index, location = self._lex_word(text, index, location, start_location)
                tokens.append(token)
                continue
            if char == '"':
                token, index, location = self._lex_string(text, index, location, start_location)
                if token is not None:
                    tokens.append(token)
                continue
            token, index, location = self._lex_punctuation(text, index, location, start_location)
            if token is not None:
                tokens.append(token)
        tokens.append(Token(TokenKind.EOF, "", location, span=1))
        return tuple(tokens)

    def _lex_number(
        self, text: str, index: int, location: SourceLocation, start: SourceLocation
    ) -> tuple[Token, int, SourceLocation]:
        end = index
        while end < len(text) and text[end].isdigit():
            end += 1
        lexeme = text[index:end]
        consumed = lexeme
        if end < len(text) and (text[end].isalpha() or text[end] == "_"):
            suffix_start = end
            while end < len(text) and (text[end].isalnum() or text[end] == "_"):
                end += 1
            suffix = text[suffix_start:end]
            consumed = lexeme + suffix
            self._report("OME2004", start, consumed, text)
        return (
            Token(TokenKind.INT, lexeme, start, value=int(lexeme), span=len(consumed)),
            end,
            start.advance(consumed),
        )

    def _lex_word(
        self, text: str, index: int, location: SourceLocation, start: SourceLocation
    ) -> tuple[Token, int, SourceLocation]:
        end = index
        while end < len(text) and (text[end].isalnum() or text[end] == "_"):
            end += 1
        lexeme = text[index:end]
        kind = TokenKind.KEYWORD if lexeme in KEYWORDS else TokenKind.IDENT
        token = (
            Token(TokenKind.KEYWORD, lexeme, start, value=lexeme)
            if kind is TokenKind.KEYWORD
            else Token(TokenKind.IDENT, lexeme, start, value=lexeme)
        )
        return token, end, start.advance(lexeme)

    def _lex_string(
        self, text: str, index: int, location: SourceLocation, start: SourceLocation
    ) -> tuple[Token | None, int, SourceLocation]:
        end = index + 1
        value: list[str] = []
        current = start.advance('"')
        terminated = False
        while end < len(text):
            char = text[end]
            if char == "\n":
                break
            if char == '"':
                current = current.advance(char)
                end += 1
                terminated = True
                break
            if char == "\\":
                if end + 1 >= len(text) or text[end + 1] not in _ESCAPES:
                    self._report("OME2003", current.moved(1), text[end + 1 : end + 2], text)
                    consumed = text[end : end + 2]
                    current = current.advance(consumed)
                    end += len(consumed)
                    continue
                value.append(_ESCAPES[text[end + 1]])
                consumed = text[end : end + 2]
                current = current.advance(consumed)
                end += len(consumed)
                continue
            value.append(char)
            current = current.advance(char)
            end += 1
        lexeme = text[index:end]
        if not terminated:
            self._report("OME2002", start, lexeme, text)
            return None, end, current
        return Token(TokenKind.STRING, lexeme, start, value="".join(value)), end, current

    def _lex_punctuation(
        self, text: str, index: int, location: SourceLocation, start: SourceLocation
    ) -> tuple[Token | None, int, SourceLocation]:
        two = text[index : index + 2]
        pairs = {
            "==": TokenKind.EQ,
            "!=": TokenKind.NEQ,
            "<=": TokenKind.LE,
            ">=": TokenKind.GE,
            "->": TokenKind.ARROW,
        }
        if two in pairs:
            return Token(pairs[two], two, start), index + 2, start.advance(two)
        singles = {
            "+": TokenKind.PLUS,
            "-": TokenKind.MINUS,
            "*": TokenKind.STAR,
            "/": TokenKind.SLASH,
            "%": TokenKind.PERCENT,
            "=": TokenKind.ASSIGN,
            "<": TokenKind.LT,
            ">": TokenKind.GT,
            "(": TokenKind.LPAREN,
            ")": TokenKind.RPAREN,
            "{": TokenKind.LBRACE,
            "}": TokenKind.RBRACE,
            ":": TokenKind.COLON,
            ";": TokenKind.SEMI,
            ",": TokenKind.COMMA,
        }
        char = text[index]
        if char in singles:
            return Token(singles[char], char, start), index + 1, start.advance(char)
        self._report("OME2001", start, char, text)
        return None, index + 1, start.advance(char)

    def _report(self, code: str, location: SourceLocation, text: str, source: str) -> None:
        if self.collector is None:
            return
        excerpt = _line_excerpt(source, location.line)
        self.collector.emit(
            code,
            _message_for(code, text),
            location=location,
            excerpt=excerpt,
            span=max(1, len(text)),
        )

def _message_for(code: str, text: str) -> str:
    if code == "OME2001":
        return f"illegal character {text!r} in input"
    if code == "OME2002":
        return "unterminated string literal"
    if code == "OME2003":
        return f"invalid escape sequence {text!r} in string literal"
    return f"malformed numeric literal {text!r}"

def _line_excerpt(source: str, line: int) -> str:
    lines = source.split("\n")
    if 1 <= line <= len(lines):
        return lines[line - 1]
    return ""

def tokenize(source: str, *, filename: str = "<input>", collector: DiagnosticCollector | None = None) -> tuple[Token, ...]:
    """Lex ``source`` into tokens, reporting lexical problems to ``collector``."""
    return Lexer(source, filename=filename, collector=collector).tokenize()
