import json
from pathlib import Path

from Parser.translator.ir_builder import build_data_model
from Parser.uml.lexer import Lexer
from Parser.uml.parser import Parser


def extract_expected(output_ast: dict) -> tuple[set[str], set[tuple[str, str]], set[tuple[str, str]], int]:
    """Pulls classes, (class, attr), (class, method), and relation count from Output_AST."""
    classes: set[str] = set()
    attributes: set[tuple[str, str]] = set()
    methods: set[tuple[str, str]] = set()
    relation_count = 0

    for node in output_ast.get("children", []):
        if node.get("type") != "class":
            continue
        cls_name = node["value"]
        classes.add(cls_name)

        for child in node.get("children", []):
            ctype = child.get("type")
            if ctype == "attribute":
                attributes.add((cls_name, child["value"]))
            elif ctype == "method":
                # Strip parameters like "updateStock(amount : int)" -> "updateStock"
                m_name = child["value"].split("(")[0].strip()
                methods.add((cls_name, m_name))
            elif ctype == "relation":
                relation_count += 1

    return classes, attributes, methods, relation_count


def main() -> None:
    dataset_path = Path("tests/fixtures/json/PlantUCD_dataset_test.json")
    entries = json.loads(dataset_path.read_text(encoding="utf-8"))

    total = len(entries)
    parsed_ok = 0
    attr_matches = 0
    method_matches = 0
    rel_matches = 0
    failures: list[str] = []

    for item in entries:
        tag = f"{item.get('Model')}#{item.get('RequirementIndex')}"
        raw_uml = "@startuml\n" + item.get("PlantUML", "") + "\n@enduml"
        exp_classes, exp_attrs, exp_methods, exp_rels = extract_expected(
            item.get("Output_AST", {})
        )

        try:
            tokens = Lexer(raw_uml).tokenize()
            ast = Parser(tokens).parse()
            ir = build_data_model(ast)
            parsed_ok += 1

            got_attrs = {
                (e.name, a.name) for e in ir.entities for a in e.attributes
            }
            got_methods = {
                (e.name, m.name) for e in ir.entities for m in e.methods
            }
            got_rels = len(ir.relationships)

            if got_attrs == exp_attrs:
                attr_matches += 1
            if got_methods == exp_methods:
                method_matches += 1
            if got_rels == exp_rels:
                rel_matches += 1

        except Exception as exc:
            failures.append(f"{tag}: {exc}")

    print(f"Total snippets:   {total}")
    print(f"Parsed without error: {parsed_ok}/{total} ({parsed_ok / total:.1%})")
    print(f"Attribute exact match: {attr_matches}/{parsed_ok}")
    print(f"Method exact match:    {method_matches}/{parsed_ok}")
    print(f"Relation count match:  {rel_matches}/{parsed_ok}")

    if failures:
        print("\nSample parse failures (first 10):")
        for fail in failures[:10]:
            print(f"  - {fail}")


if __name__ == "__main__":
    main()