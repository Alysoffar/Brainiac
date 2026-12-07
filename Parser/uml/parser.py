from Parser.models.ast_nodes import (
    AttributeNode,
    ClassNode,
    DiagramAST,
    MethodNode,
    ParamNode,
    RelationNode,
)
from .tokens import Token, TokenType


class ParserError(Exception):
    """Raised when the token stream violates PlantUML class diagram grammar."""
    pass


CLASS_START_TOKENS = {
    TokenType.ABSTRACT,
    TokenType.CLASS,
    TokenType.INTERFACE,
    TokenType.ENUM,
}


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0

    def _current(self) -> Token:
        return self.tokens[self.pos]

    def _advance(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.type != TokenType.EOF:
            self.pos += 1
        return tok

    def _expect(self, token_type: TokenType) -> Token:
        tok = self._current()
        if tok.type != token_type:
            raise ParserError(
                f"Expected {token_type.name}, got {tok.type.name} ('{tok.value}') "
                f"at line {tok.line}, col {tok.col}"
            )
        return self._advance()

    def _skip_newlines(self) -> None:
        while self._current().type == TokenType.NEWLINE:
            self._advance()

    def parse(self) -> DiagramAST:
        ast = DiagramAST()
        self._skip_newlines()

        # Optional @startuml
        if self._current().type == TokenType.STARTUML:
            self._advance()
            self._skip_newlines()

        while self._current().type not in (TokenType.ENDUML, TokenType.EOF):
            tok = self._current()

            if tok.type in CLASS_START_TOKENS:
                ast.classes.append(self._parse_class())
            elif tok.type == TokenType.IDENTIFIER:
                ast.relations.append(self._parse_relation())
            else:
                raise ParserError(
                    f"Unexpected token {tok.type.name} ('{tok.value}') "
                    f"at line {tok.line}, col {tok.col}"
                )

            self._skip_newlines()

        # Optional @enduml
        if self._current().type == TokenType.ENDUML:
            self._advance()

        return ast

    def _parse_class(self) -> ClassNode:
        # Handle 'abstract class' vs 'class' / 'interface' / 'enum'
        if self._current().type == TokenType.ABSTRACT:
            self._advance()
            self._expect(TokenType.CLASS)
            kind = "abstract class"
        else:
            kind = self._advance().value

        name = self._expect(TokenType.IDENTIFIER).value
        node = ClassNode(name=name, kind=kind)

        # Empty class declaration (e.g., 'class AuditLog')
        if self._current().type != TokenType.LBRACE:
            return node

        self._advance()  # consume '{'
        self._skip_newlines()

        while self._current().type != TokenType.RBRACE:
            if self._current().type == TokenType.EOF:
                raise ParserError(f"Unclosed class block for '{name}'")
            self._parse_member(node)
            self._skip_newlines()

        self._advance()  # consume '}'
        return node

    def _parse_member(self, cls: ClassNode) -> None:
        visibility: str | None = None
        if self._current().type == TokenType.VISIBILITY:
            visibility = self._advance().value

        member_name = self._expect(TokenType.IDENTIFIER).value

        # 1-token lookahead: '(' means Method, anything else means Attribute
        if self._current().type == TokenType.LPAREN:
            params = self._parse_params()
            return_type: str | None = None
            if self._current().type == TokenType.COLON:
                self._advance()
                return_type = self._expect(TokenType.IDENTIFIER).value
            cls.methods.append(
                MethodNode(
                    name=member_name,
                    params=params,
                    return_type=return_type,
                    visibility=visibility,
                )
            )
        else:
            attr_type: str | None = None
            if self._current().type == TokenType.COLON:
                self._advance()
                attr_type = self._expect(TokenType.IDENTIFIER).value
            cls.attributes.append(
                AttributeNode(
                    name=member_name,
                    attr_type=attr_type,
                    visibility=visibility,
                )
            )

    def _parse_params(self) -> list[ParamNode]:
        params: list[ParamNode] = []
        self._expect(TokenType.LPAREN)

        while self._current().type != TokenType.RPAREN:
            param_name = self._expect(TokenType.IDENTIFIER).value
            param_type: str | None = None

            if self._current().type == TokenType.COLON:
                self._advance()
                param_type = self._expect(TokenType.IDENTIFIER).value

            params.append(ParamNode(name=param_name, param_type=param_type))

            if self._current().type == TokenType.COMMA:
                self._advance()

        self._expect(TokenType.RPAREN)
        return params

    def _parse_relation(self) -> RelationNode:
        source = self._expect(TokenType.IDENTIFIER).value

        source_mult: str | None = None
        if self._current().type == TokenType.STRING:
            source_mult = self._advance().value

        arrow = self._expect(TokenType.ARROW).value

        target_mult: str | None = None
        if self._current().type == TokenType.STRING:
            target_mult = self._advance().value

        target = self._expect(TokenType.IDENTIFIER).value

        label: str | None = None
        if self._current().type == TokenType.COLON:
            self._advance()
            label_parts: list[str] = []
            while self._current().type not in (TokenType.NEWLINE, TokenType.EOF):
                label_parts.append(self._advance().value)
            label = " ".join(label_parts)

        return RelationNode(
            source=source,
            target=target,
            arrow=arrow,
            source_multiplicity=source_mult,
            target_multiplicity=target_mult,
            label=label,
        )