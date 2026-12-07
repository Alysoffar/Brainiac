from Parser.models.ast_nodes import DiagramAST
from Parser.models.ir import (
    AttributeIR,
    DataModelIR,
    EntityIR,
    MethodIR,
    ParamIR,
    RelationshipIR,
    RelationType,
    Visibility,
)

VISIBILITY_MAP: dict[str, Visibility] = {
    "+": "public",
    "-": "private",
    "#": "protected",
    "~": "package",
}

# Maps raw PlantUML arrow -> (semantic RelationType, flip_source_and_target)
ARROW_MAP: dict[str, tuple[RelationType, bool]] = {
    "--|>": ("inheritance", False),
    "<|--": ("inheritance", True),
    "..|>": ("realization", False),
    "<|..": ("realization", True),
    "*--": ("composition", False),
    "--*": ("composition", True),
    "o--": ("aggregation", False),
    "--o": ("aggregation", True),
    "-->": ("association", False),
    "<--": ("association", True),
    "--": ("association", False),
    "..>": ("dependency", False),
    "<..": ("dependency", True),
    "..": ("dependency", False),
}


def _make_entity_id(name: str) -> str:
    return f"ent_{name}"


def build_data_model(ast: DiagramAST) -> DataModelIR:
    entities: list[EntityIR] = []

    for cls in ast.classes:
        default_vis: Visibility = "unspecified" if cls.kind == "enum" else "public"

        attributes = [
            AttributeIR(
                name=attr.name,
                type=attr.attr_type or ("enum_value" if cls.kind == "enum" else "Any"),
                visibility=VISIBILITY_MAP.get(attr.visibility or "", default_vis),
            )
            for attr in cls.attributes
        ]

        methods = [
            MethodIR(
                name=method.name,
                params=[
                    ParamIR(name=p.name, type=p.param_type or "Any")
                    for p in method.params
                ],
                returns=method.return_type or "void",
                visibility=VISIBILITY_MAP.get(method.visibility or "", "public"),
            )
            for method in cls.methods
        ]

        entities.append(
            EntityIR(
                id=_make_entity_id(cls.name),
                name=cls.name,
                kind=cls.kind,  # type: ignore[arg-type]
                attributes=attributes,
                methods=methods,
            )
        )

    relationships: list[RelationshipIR] = []

    for rel in ast.relations:
        rel_type, should_flip = ARROW_MAP.get(rel.arrow, ("association", False))

        if should_flip:
            source_id = _make_entity_id(rel.target)
            target_id = _make_entity_id(rel.source)
            src_mult = rel.target_multiplicity
            tgt_mult = rel.source_multiplicity
        else:
            source_id = _make_entity_id(rel.source)
            target_id = _make_entity_id(rel.target)
            src_mult = rel.source_multiplicity
            tgt_mult = rel.target_multiplicity

        relationships.append(
            RelationshipIR(
                source=source_id,
                target=target_id,
                type=rel_type,
                source_multiplicity=src_mult,
                target_multiplicity=tgt_mult,
                label=rel.label,
            )
        )

    return DataModelIR(entities=entities, relationships=relationships)