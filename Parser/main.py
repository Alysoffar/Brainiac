import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Parser.json_engine.normalizer import normalize_business_ops
from Parser.json_engine.sanitizer import sanitize_json
from Parser.models.ir import DataModelIR, UnifiedIR
from Parser.translator.ir_builder import build_data_model
from Parser.translator.linker import link_ir
from Parser.uml.lexer import Lexer
from Parser.uml.parser import Parser


def run_pipeline(
    uml_path: Path | None = None,
    json_path: Path | None = None,
) -> UnifiedIR:
    data_model: DataModelIR | None = None
    normalized_ops = None

    if uml_path and uml_path.exists():
        raw_uml = uml_path.read_text(encoding="utf-8")
        tokens = Lexer(raw_uml).tokenize()
        ast = Parser(tokens).parse()
        data_model = build_data_model(ast)

    if json_path and json_path.exists():
        raw_json = json_path.read_text(encoding="utf-8")
        sanitized_ops = sanitize_json(raw_json)
        normalized_ops = normalize_business_ops(sanitized_ops)

    return link_ir(
        data_model=data_model,
        normalized_ops=normalized_ops,
        uml_source=uml_path.name if (uml_path and uml_path.exists()) else "",
        json_source=json_path.name if (json_path and json_path.exists()) else "",
    )


def main() -> None:
    parser_dir = Path(__file__).resolve().parent
    uml_dir = parser_dir / "tests" / "fixtures" / "uml"
    json_dir = parser_dir / "tests" / "fixtures" / "json"
    output_dir = parser_dir / "output"
    output_dir.mkdir(exist_ok=True)

    # Collect domain stems from both folders
    uml_stems = {p.stem for p in uml_dir.glob("*.puml")} if uml_dir.exists() else set()
    json_stems = (
        {p.stem.removesuffix("_ops") for p in json_dir.glob("*_ops.json")}
        if json_dir.exists()
        else set()
    )
    all_stems = sorted(uml_stems | json_stems)

    for stem in all_stems:
        uml_path = uml_dir / f"{stem}.puml"
        json_path = json_dir / f"{stem}_ops.json"

        has_uml = uml_path.exists()
        has_json = json_path.exists()
        mode = "UML+JSON" if (has_uml and has_json) else ("UML-only" if has_uml else "JSON-only")

        unified_ir = run_pipeline(
            uml_path=uml_path if has_uml else None,
            json_path=json_path if has_json else None,
        )

        output_path = output_dir / f"{stem}_unified_ir.json"
        output_path.write_text(
            unified_ir.model_dump_json(indent=2, exclude_none=True),
            encoding="utf-8",
        )

        ent_count = len(unified_ir.data_model.entities) if unified_ir.data_model else 0
        pol_count = (
            len(unified_ir.business_ops.visibility_policies)
            if unified_ir.business_ops
            else 0
        )
        wf_count = (
            len(unified_ir.business_ops.workflows)
            if unified_ir.business_ops
            else 0
        )

        print(
            f"[OK] {stem} ({mode}) -> {output_path} | "
            f"entities={ent_count}, policies={pol_count}, "
            f"workflows={wf_count}, warnings={len(unified_ir.audit.warnings)}"
        )
        for warning in unified_ir.audit.warnings:
            print(f"     [WARN] {warning}")


if __name__ == "__main__":
    main()