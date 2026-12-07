from pathlib import Path
import pytest

from Parser.uml.lexer import Lexer
from Parser.uml.parser import Parser

UML_FIXTURES = Path(__file__).parent.parent / "fixtures"
UML_FILES = sorted(UML_FIXTURES.glob("*.puml"))


@pytest.mark.parametrize("uml_path", UML_FILES, ids=lambda p: p.name)
def test_uml_diagram_dynamically(uml_path: Path):
    raw_text = uml_path.read_text(encoding="utf-8")

    # 1. Lex & Parse
    tokens = Lexer(raw_text).tokenize()
    ast = Parser(tokens).parse()

    # 2. Universal structural invariants (works on ANY class diagram)
    assert len(ast.classes) > 0, f"{uml_path.name}: No classes were parsed"

    class_names = {cls.name for cls in ast.classes}
    assert len(class_names) == len(ast.classes), f"{uml_path.name}: Duplicate class names found"

    for cls in ast.classes:
        assert cls.name.strip() != ""
        assert cls.kind in {"class", "interface", "enum", "abstract class"}

    for rel in ast.relations:
        assert rel.source in class_names, f"{uml_path.name}: Relation source '{rel.source}' not declared as a class"
        assert rel.target in class_names, f"{uml_path.name}: Relation target '{rel.target}' not declared as a class"
        assert rel.arrow.strip() != ""

    # Print a quick dynamic summary when run with `pytest -s`
    print(f"\n[{uml_path.name}] -> {len(ast.classes)} classes, {len(ast.relations)} relations")