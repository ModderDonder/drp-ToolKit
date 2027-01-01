
from collections.abc import Iterable

from .models import DetectionResult, FormatDefinition


class FormatDetector:
    def __init__(
        self,
        formats: Iterable[FormatDefinition],
    ) -> None:
        self.formats = tuple(
            sorted(
                formats,
                key=lambda item: item.priority,
                reverse=True,
            )
        )

    def detect(
        self,
        data: bytes | bytearray | memoryview,
    ) -> DetectionResult:
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("data must be bytes-like")

        data = bytes(data)

        for definition in self.formats:
            if all(
                data[
                    signature.offset:
                    signature.offset + len(signature.data)
                ] == signature.data
                for signature in definition.signatures
            ):
                return DetectionResult(definition=definition)

        return DetectionResult(definition=None)
