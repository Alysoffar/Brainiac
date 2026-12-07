from dataclasses import dataclass
from enum import Enum, auto

class TokenType(Enum):
    STARTUML = auto()     # @startuml
    ENDUML = auto()       # @enduml

    # Keywords
    CLASS = auto()        # class
    INTERFACE = auto()    # interface
    ENUM = auto()         # enum
    ABSTRACT = auto()     # abstract

    # Symbols & Punctuation
    LBRACE = auto()       # {
    RBRACE = auto()       # }
    LPAREN = auto()       # (
    RPAREN = auto()       # )
    COLON = auto()        # :
    COMMA = auto()        # ,

    # Visibility Modifiers
    VISIBILITY = auto()   # +, -, #, ~

    # Relationships
    ARROW = auto()        # -->, <--, --|>, *--, o--, ..|>

    # Literals & Names
    IDENTIFIER = auto()   # Shipment, weight, Float
    STRING = auto()       # "0..*", "1"

    # Control
    NEWLINE = auto()      # \n
    EOF = auto()

@dataclass(frozen=True)
class Token:
    type: TokenType
    value: str
    line: int
    col: int