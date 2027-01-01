
from dataclasses import dataclass
from typing import Literal


Confidence = Literal["high", "medium", "low"]
DetectionConfidence = Literal["high", "medium", "low", "none"]


@dataclass(frozen=True)
class Signature:
    offset: int
    data: bytes


@dataclass(frozen=True)
class FormatDefinition:
    name: str
    extension: str
    category: str
    signatures: tuple[Signature, ...]
    confidence: Confidence
    priority: int
    descriptions: dict[str, str]
    references: tuple[str, ...]
    notes: str

    def get_description(self, language: str = "ja") -> str:
        """Return a description using language fallback."""
        for lang in (language, "en", "ja"):
            description = self.descriptions.get(lang, "")
            if description.strip():
                return description

        return self.name


@dataclass(frozen=True)
class DetectionResult:
    definition: FormatDefinition | None

    @property
    def is_known(self) -> bool:
        return self.definition is not None

    @property
    def name(self) -> str:
        if self.definition is None:
            return "Unknown"
        return self.definition.name

    @property
    def extension(self) -> str:
        if self.definition is None:
            return ".bin"
        return self.definition.extension

    @property
    def confidence(self) -> DetectionConfidence:
        if self.definition is None:
            return "none"
        return self.definition.confidence
