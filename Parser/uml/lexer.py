from Parser.uml.tokens import Token, TokenType


class LexerError(Exception):
    """Raised when the lexer encounters an invalid character or unterminated string."""
    pass


# Longest-match first so multi-char arrows are always matched before single chars
ARROWS = (
    "<|--",
    "--|>",
    "<|..",
    "..|>",
    "*--",
    "--*",
    "o--",
    "--o",
    "-->",
    "<--",
    "..>",
    "<..",
    "--",
    "..",
)

KEYWORDS = {
    "class": TokenType.CLASS,
    "interface": TokenType.INTERFACE,
    "enum": TokenType.ENUM,
    "abstract": TokenType.ABSTRACT,
}

SINGLE_CHAR_TOKENS = {
    "{": TokenType.LBRACE,
    "}": TokenType.RBRACE,
    "(": TokenType.LPAREN,
    ")": TokenType.RPAREN,
    ":": TokenType.COLON,
    ",": TokenType.COMMA,
}

VISIBILITY_CHARS = {"+", "-", "#", "~"}


class Lexer:
    def __init__(self, source: str) -> None:
        self.source = source
        self.length = len(source)
        self.pos = 0
        self.line = 1
        self.col = 1

    def _peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        return self.source[idx] if idx < self.length else ""

    def _advance(self, count: int = 1) -> str:
        chunk = self.source[self.pos : self.pos + count]
        for ch in chunk:
            if ch == "\n":
                self.line += 1
                self.col = 1
            else:
                self.col += 1
        self.pos += count
        return chunk

    def _skip_line(self) -> None:
        while self.pos < self.length and self._peek() != "\n":
            self._advance()

    def _read_string(self) -> Token:
        start_line, start_col = self.line, self.col
        self._advance()  # opening quote
        chars: list[str] = []

        while self.pos < self.length and self._peek() != '"':
            if self._peek() == "\n":
                raise LexerError(f"Unterminated string at line {start_line}, col {start_col}")
            chars.append(self._advance())

        if self.pos >= self.length:
            raise LexerError(f"Unterminated string at line {start_line}, col {start_col}")

        self._advance()  # closing quote
        return Token(TokenType.STRING, "".join(chars), start_line, start_col)

    def _read_identifier(self) -> Token:
        start_line, start_col = self.line, self.col
        chars: list[str] = []

        while self.pos < self.length and (self._peek().isalnum() or self._peek() in ("_", ".")):
            # Stop before ".." arrow
            if self._peek() == "." and self._peek(1) == ".":
                break
            chars.append(self._advance())

        # Handle generic types attached to an identifier (e.g., List<String>)
        if self._peek() == "<":
            depth = 0
            while self.pos < self.length:
                c = self._peek()
                if c == "\n":
                    break
                chars.append(self._advance())
                if c == "<":
                    depth += 1
                elif c == ">":
                    depth -= 1
                    if depth == 0:
                        break

        value = "".join(chars)
        token_type = KEYWORDS.get(value, TokenType.IDENTIFIER)
        return Token(token_type, value, start_line, start_col)

    def _match_arrow(self) -> Token | None:
        for arrow in ARROWS:
            if self.source.startswith(arrow, self.pos):
                start_line, start_col = self.line, self.col
                self._advance(len(arrow))
                return Token(TokenType.ARROW, arrow, start_line, start_col)
        return None

    def tokenize(self) -> list[Token]:
        tokens: list[Token] = []

        while self.pos < self.length:
            ch = self._peek()

            # 1. Skip horizontal whitespace & trailing semicolons
            if ch in (" ", "\t", "\r", ";"):
                self._advance()
                continue

            # 2. Newlines
            if ch == "\n":
                tokens.append(Token(TokenType.NEWLINE, "\n", self.line, self.col))
                self._advance()
                continue

            # 3. Single-line comments (' ...) and @directives (@startuml / @enduml)
            if ch in ("'", "@"):
                self._skip_line()
                continue

            # 4. Multi-character arrows (MUST run before visibility '-' and '<' / '>' fallback)
            arrow_token = self._match_arrow()
            if arrow_token is not None:
                tokens.append(arrow_token)
                continue

            # 5. Single-character punctuation
            if ch in SINGLE_CHAR_TOKENS:
                tokens.append(Token(SINGLE_CHAR_TOKENS[ch], ch, self.line, self.col))
                self._advance()
                continue

            # 6. Visibility modifiers (+, -, #, ~)
            if ch in VISIBILITY_CHARS:
                tokens.append(Token(TokenType.VISIBILITY, ch, self.line, self.col))
                self._advance()
                continue

            # 7. Quoted strings ("1", "0..*", "bookmarked by")
            if ch == '"':
                tokens.append(self._read_string())
                continue

            # 8. Identifiers, keywords, and generic types
            if ch.isalpha() or ch == "_":
                tokens.append(self._read_identifier())
                continue

            # 9. Fallback: standalone reading-direction markers in relation labels (e.g., ": has >")
            if ch in (">", "<"):
                self._advance()
                continue

            raise LexerError(f"Unexpected character '{ch}' at line {self.line}, col {self.col}")

        tokens.append(Token(TokenType.EOF, "", self.line, self.col))
        return tokens