import json
from collections import defaultdict
from pathlib import Path

from Parser.translator.ir_builder import build_data_model
from Parser.translator.linker import link_ir
from Parser.uml.lexer import Lexer
from Parser.uml.parser import Parser


def main() -> None:
    dataset_path = Path("tests/fixtures/json/PlantUCD_dataset_test.json")
    output_dir = Path("output/dataset")
    output_dir.mkdir(parents=True, exist_ok=True)

    entries = json.loads(dataset_path.read_text(encoding="utf-8"))

    # Group all PlantUML snippets by Model (e.g., H29, H28, H27...)
    models_uml: dict[str, list[str]] = defaultdict(list)
    for item in entries:
        model_id = item.get("Model", "unknown")
        uml_snippet = item.get("PlantUML", "").strip()
        if uml_snippet:
            models_uml[model_id].append(uml_snippet)

    for model_id, snippets in sorted(models_uml.items()):
        combined_uml = "@startuml\n" + "\n\n".join(snippets) + "\n@enduml"
        try:
            tokens = Lexer(combined_uml).tokenize()
            ast = Parser(tokens).parse()
            data_model = build_data_model(ast)
            unified_ir = link_ir(
                data_model=data_model,
                normalized_ops=None,
                uml_source=f"{dataset_path.name}#{model_id}",
            )

            out_path = output_dir / f"{model_id}_ir.json"
            out_path.write_text(
                unified_ir.model_dump_json(indent=2, exclude_none=True),
                encoding="utf-8",
            )
            print(
                f"[OK] {model_id} -> {out_path} | "
                f"entities={len(data_model.entities)}, "
                f"relations={len(data_model.relationships)}"
            )
        except Exception as exc:
            print(f"[FAIL] {model_id}: {exc}")


if __name__ == "__main__":
    main()