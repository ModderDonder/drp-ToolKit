"""Manage and load multiple format definition files."""

from collections.abc import Iterable
from pathlib import Path

from .loader import FormatDefinitionError, load_formats
from .models import FormatDefinition


class FormatRegistry:
    """Select and load format definitions from JSON files."""

    def __init__(self, directory: str | Path = "formats") -> None:
        self.directory = Path(directory)

    def list_files(self) -> tuple[Path, ...]:
        """List JSON files directly inside the formats directory."""

        if not self.directory.is_dir():
            raise FormatDefinitionError(
                f"Format directory not found: {self.directory}"
            )

        return tuple(
            sorted(
                (
                    path
                    for path in self.directory.iterdir()
                    if path.is_file() and path.suffix.lower() == ".json"
                ),
                key=lambda path: (path.name.casefold(), path.name),
            )
        )

    def _resolve_path(self, path: str | Path) -> Path:
        """Resolve a filename or a path to a JSON file."""

        path = Path(path)

        # ファイル名だけなら formats フォルダーを基準にする。
        if not path.is_absolute() and path.parent == Path("."):
            path = self.directory / path

        if not path.is_file():
            raise FormatDefinitionError(
                f"Format file not found: {path}"
            )

        if path.suffix.lower() != ".json":
            raise FormatDefinitionError(
                f"Expected a JSON file: {path}"
            )

        return path.resolve()

    def select_files(
        self,
        *,
        disable: Iterable[str | Path] = (),
        add: Iterable[str | Path] = (),
        only: Iterable[str | Path] | None = None,
    ) -> tuple[Path, ...]:
        """Select the files to use for detection."""

        disabled = tuple(disable)
        added = tuple(add)

        if only is not None:
            if disabled or added:
                raise FormatDefinitionError(
                    "only cannot be combined with disable or add"
                )

            selected = tuple(
                self._resolve_path(path) for path in only
            )

            if not selected:
                raise FormatDefinitionError(
                    "only must contain at least one file"
                )

        else:
            base = tuple(
                path.resolve() for path in self.list_files()
            )
            excluded = {
                self._resolve_path(path) for path in disabled
            }

            for path in excluded:
                if path not in base:
                    raise FormatDefinitionError(
                        f"Cannot disable an unregistered file: {path}"
                    )

            selected = tuple(
                path for path in base if path not in excluded
            ) + tuple(
                self._resolve_path(path) for path in added
            )

        if len(selected) != len(set(selected)):
            raise FormatDefinitionError(
                "Duplicate format file specified"
            )

        return selected

    def load(
        self,
        *,
        disable: Iterable[str | Path] = (),
        add: Iterable[str | Path] = (),
        only: Iterable[str | Path] | None = None,
    ) -> tuple[FormatDefinition, ...]:
        """Load and combine the selected format definitions."""

        files = self.select_files(
            disable=disable,
            add=add,
            only=only,
        )

        result: list[FormatDefinition] = []
        sources: dict[str, Path] = {}

        for path in files:
            try:
                definitions = load_formats(path)
            except (OSError, UnicodeError, FormatDefinitionError) as exc:
                raise FormatDefinitionError(
                    f"{path}: {exc}"
                ) from exc

            for definition in definitions:
                key = definition.name.casefold()

                if key in sources:
                    raise FormatDefinitionError(
                        f"Duplicate format name: {definition.name!r} "
                        f"({sources[key]} and {path})"
                    )

                sources[key] = path
                result.append(definition)

        return tuple(result)