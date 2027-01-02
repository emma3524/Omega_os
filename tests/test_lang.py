"""Tests for the OMEGA-Lang front end: lexer, parser, semantic analysis."""

from __future__ import annotations

import pytest

from omega.core.diagnostics import DiagnosticCollector
from omega.lang import analyse, parse, tokenize
from omega.lang.semantics import INT, STRING, always_returns
from omega.lang.syntax import BinaryExpr, StringLiteral, walk


def codes(collector: DiagnosticCollector) -> set[str]:
    return {diagnostic.code for diagnostic in collector.diagnostics}


def one_function_body(source: str):
    result = parse(source)
    assert not result.collector.has_errors()
    return result.program.functions[0].body


class TestLexer:
    def test_token_kinds_and_locations(self) -> None:
        tokens = tokenize("func main() { let x = 42; }")
        lexemes = [token.lexeme for token in tokens]
        assert lexemes[:7] == ["func", "main", "(", ")", "{", "let", "x"]
        assert tokens[6].location.column == 19
        assert tokens[-1].kind.value == "end of input"

    def test_keywords_and_identifiers(self) -> None:
        tokens = tokenize("let while x whilex")
        assert [token.kind.name for token in tokens[:4]] == [
            "KEYWORD",
            "KEYWORD",
            "IDENT",
            "IDENT",
        ]

    def test_string_escapes(self) -> None:
        tokens = tokenize('"a\\n\\t\\"b\\""')
        assert tokens[0].value == 'a\n\t"b"'
        assert tokens[0].lexeme == '"a\\n\\t\\"b\\""'

    def test_comment_and_whitespace_are_skipped(self) -> None:
        tokens = tokenize("1 # ignored\n  2")
        assert [token.lexeme for token in tokens[:2]] == ["1", "2"]
        assert tokens[1].location.line == 2

    @pytest.mark.parametrize(
        ("source", "code"),
        [
            ("let x = 1 @ 2;", "OME2001"),
            ('func main() { let s = "open;', "OME2002"),
            ('func main() { let s = "bad\\q"; }', "OME2003"),
            ("func main() { let n = 12abc; }", "OME2004"),
        ],
    )
    def test_lexical_errors(self, source: str, code: str) -> None:
        collector = DiagnosticCollector()
        tokenize(source, filename="lex.om", collector=collector)
        assert code in codes(collector)

    def test_malformed_number_does_not_crash_the_parser(self) -> None:
        collector = DiagnosticCollector()
        result = parse("func main() { let n = 12abc; }", collector=collector)
        assert "OME2004" in codes(collector)
        assert result.program.functions


class TestParser:
    def test_full_program_structure(self) -> None:
        source = (
            "func add(a: int, b: int) -> int {\n"
            "    return a + b;\n"
            "}\n"
            "func main() {\n"
            "    let t = add(2, 3);\n"
            "    var s: string = \"x\";\n"
            "    if t > 1 { s = \"y\"; } else if t < 0 { s = \"n\"; } else { s = \"z\"; }\n"
            "    while t < 10 { t = t + 1; }\n"
            "    { break; }\n"
            "}\n"
        )
        result = parse(source)
        assert not result.collector.has_errors()
        program = result.program
        assert [function.name for function in program.functions] == ["add", "main"]
        assert program.functions[0].return_type == "int"
        assert program.functions[0].params[1].type_name == "int"
        assert program.count_statements() == 14

    def test_precedence_and_unary(self) -> None:
        body = one_function_body(
            "func main() { let x = -1 + 2 * 3; let y = not (1 < 2) and true; }"
        )
        first = body.statements[0].value
        assert isinstance(first, BinaryExpr) and first.operator == "+"
        assert first.right.operator == "*"
        second = body.statements[1].value
        assert second.operator == "and"
        assert second.left.operator == "not"

    def test_render_round_trip_preserves_structure(self) -> None:
        source = (
            "func f(n: int) -> int {\n"
            "    if n > 0 { return n; } else { return 0 - n; }\n"
            "}\n"
            "func main() { let s = \"a\\nb\"; f(1 + 2 % 3); }\n"
        )
        first = parse(source)
        assert not first.collector.has_errors()
        second = parse(first.program.render())
        assert not second.collector.has_errors()
        assert second.program.key() == first.program.key()

    def test_duplicate_parameter_reported(self) -> None:
        collector = DiagnosticCollector()
        parse("func f(a: int, a: int) {}", collector=collector)
        assert "OME2103" in codes(collector)

    def test_statement_recovery_reports_multiple_errors(self) -> None:
        collector = DiagnosticCollector()
        parse(
            "func main() { let = 1; + ; var x = 3; }",
            filename="p.om",
            collector=collector,
        )
        assert codes(collector) >= {"OME2101", "OME2102"}
        assert collector.report().startswith("p.om:")

    def test_unterminated_function_body_reports(self) -> None:
        collector = DiagnosticCollector()
        parse("func main() { let x = 1;", collector=collector)
        assert collector.has_errors()


class TestSemantics:
    def test_well_typed_program_passes_and_types_are_recorded(self) -> None:
        source = (
            "func add(a: int, b: int) -> int {\n"
            "    return a + b;\n"
            "}\n"
            "func main() {\n"
            "    let t = add(2, 3) * 2;\n"
            "    var s: string = \"ok\";\n"
            "    if t > 4 { s = \"big\"; }\n"
            "}\n"
        )
        result = parse(source)
        analysis, collector = analyse(result.program)
        assert not collector.has_errors()
        signature = analysis.functions["add"]
        assert [t.name for t in signature.param_types] == ["int", "int"]
        assert signature.return_type.name == "int"
        binary = next(
            node for node in walk(result.program) if isinstance(node, BinaryExpr)
        )
        assert analysis.type_of(binary) == INT

    @pytest.mark.parametrize(
        ("source", "code"),
        [
            ("func main() { y = 1; }", "OME3001"),
            ("func main() { use(x); } func use(n: int) {}", "OME3001"),
            ("func f() {} func f() {} func main() {}", "OME3002"),
            ("func main() { let x = 1; x = 2; }", "OME3003"),
            ("func main() { var s: string = 1; }", "OME3004"),
            ("func main() { var s = 1; s = \"a\"; }", "OME3004"),
            ("func main() { if 1 {} }", "OME3005"),
            ("func main() { while 2 {} }", "OME3005"),
            ("func f() -> int {} func main() {}", "OME3006"),
            ("func f(a: int) {} func main() { f(); }", "OME3007"),
            ("func f(a: int) {} func main() { f(\"s\"); }", "OME3007"),
            ("func main() { let x = 1 + true; }", "OME3008"),
            ("func main() { let b = not 1; }", "OME3008"),
            ("func main() { let b = true and 1; }", "OME3008"),
            ("func main() { let b = 1 == true; }", "OME3008"),
            ("func main() { var s: text = \"a\"; }", "OME3009"),
            ("func main() { break; }", "OME3010"),
            ("func main() { continue; }", "OME3010"),
            ("func main() { nope(1); }", "OME3011"),
            ("func main() { let x = 1; x(2); }", "OME3012"),
            ("func f() -> string { return 1; } func main() {}", "OME3004"),
            ("func main() { let x = 1; }", "OME3013"),
            ("func helper() {}", "OME3014"),
            ("func main() { let s = 1 == \"a\"; }", "OME3008"),
        ],
    )
    def test_semantic_errors(self, source: str, code: str) -> None:
        result = parse(source)
        _, collector = analyse(result.program)
        assert code in codes(collector), collector.report()
        if code == "OME3013":
            assert not collector.has_errors()
        else:
            assert collector.has_errors()

    def test_valid_programs_produce_no_diagnostics_at_all(self) -> None:
        source = (
            "func id(n: int) -> int {\n"
            "    return n;\n"
            "}\n"
            "func main() {\n"
            "    id(7);\n"
            "}\n"
        )
        result = parse(source)
        _, collector = analyse(result.program)
        assert not collector.diagnostics

    def test_scoping_rules(self) -> None:
        source = (
            "func main() {\n"
            "    var x = 1;\n"
            "    { var x = \"s\"; x = \"t\"; }\n"
            "    x = 2;\n"
            "}\n"
        )
        result = parse(source)
        _, collector = analyse(result.program)
        assert not collector.diagnostics

    def test_loop_control_inside_loop_is_accepted(self) -> None:
        source = (
            "func main() {\n"
            "    var i = 0;\n"
            "    while i < 3 {\n"
            "        i = i + 1;\n"
            "        continue;\n"
            "        break;\n"
            "    }\n"
            "}\n"
        )
        result = parse(source)
        _, collector = analyse(result.program)
        assert not collector.has_errors()

    def test_string_typing_reaches_literals(self) -> None:
        result = parse('func main() { let s = "hi"; }')
        analysis, collector = analyse(result.program)
        assert not collector.has_errors()
        literal = next(
            node for node in walk(result.program) if isinstance(node, StringLiteral)
        )
        assert analysis.type_of(literal) == STRING

    def test_always_returns(self) -> None:
        assert always_returns(one_function_body("func f() -> int { return 1; }"))
        assert always_returns(
            one_function_body(
                "func f(n: int) -> int { if n > 0 { return 1; } else { return 0; } }"
            )
        )
        assert not always_returns(one_function_body("func f() -> int { let x = 1; }"))
        assert not always_returns(
            one_function_body("func f(n: int) -> int { if n > 0 { return 1; } }")
        )
