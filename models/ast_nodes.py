from dataclasses import dataclass, field


@dataclass
class ParamNode:
    name: str
    param_type: str | None = None


@dataclass
class AttributeNode:
    name: str
    attr_type: str | None = None
    visibility: str | None = None


@dataclass
class MethodNode:
    name: str
    params: list[ParamNode] = field(default_factory=list)
    return_type: str | None = None
    visibility: str | None = None


@dataclass
class ClassNode:
    name: str
    kind: str = "class"  # "class", "interface", "enum", "abstract class"
    attributes: list[AttributeNode] = field(default_factory=list)
    methods: list[MethodNode] = field(default_factory=list)


@dataclass
class RelationNode:
    source: str
    target: str
    arrow: str
    source_multiplicity: str | None = None
    target_multiplicity: str | None = None
    label: str | None = None


@dataclass
class DiagramAST:
    classes: list[ClassNode] = field(default_factory=list)
    relations: list[RelationNode] = field(default_factory=list)