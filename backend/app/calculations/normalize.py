import re
from dataclasses import dataclass

SIZE_RE = re.compile(
    r"(?P<width>\d{3})\s*[/xX-]\s*(?P<aspect>\d{2})\s*(?:R|ZR|RF|-)\s*(?P<rim>\d{2})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedTyreSize:
    size: str
    load_index: str | None = None
    speed_rating: str | None = None


def normalize_tyre_size(value: str) -> NormalizedTyreSize | None:
    """Normalize common passenger tyre size strings; return None when uncertain."""
    text = " ".join(value.upper().split())
    match = SIZE_RE.search(text)
    if not match:
        return None
    suffix = text[match.end():]
    load = re.search(r"\b(\d{2,3})\s*([A-Z])\b", suffix)
    return NormalizedTyreSize(
        size=f"{match.group('width')}/{match.group('aspect')}R{match.group('rim')}",
        load_index=load.group(1) if load else None,
        speed_rating=load.group(2) if load else None,
    )


def find_duplicates(values: list[str]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for value in values:
        normalized = normalize_tyre_size(value)
        if normalized:
            groups.setdefault(normalized.size, []).append(value)
    return {size: originals for size, originals in groups.items() if len(originals) > 1}
