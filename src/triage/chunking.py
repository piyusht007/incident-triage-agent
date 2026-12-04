"""Heading-aware markdown chunking with front-matter metadata.

Each runbook is split on level-2 headings (``## Diagnosis``). Every chunk keeps the
runbook id, title, service, severity and tags so that results can be filtered and
cited as ``[runbook-id#section-slug]``. Sections longer than ``max_chars`` are split
on paragraph / list-item boundaries, never mid-sentence.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from triage.text import slugify

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
CITATION_RE = re.compile(r"\[([a-z0-9][a-z0-9-]*)#([a-z0-9][a-z0-9-]*)\]")


@dataclass
class Chunk:
    chunk_id: str
    runbook_id: str
    title: str
    section: str
    section_slug: str
    text: str
    service: str = ""
    severity: str = ""
    tags: list[str] = field(default_factory=list)
    part: int = 0

    @property
    def citation(self) -> str:
        return f"[{self.runbook_id}#{self.section_slug}]"

    def index_text(self) -> str:
        """Text used for indexing: contextual header (title/section/tags) + body."""
        return f"{self.title}\n{self.section}\n{' '.join(self.tags)}\n{self.text}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Chunk:
        return cls(**data)


def parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    """Parse a minimal ``key: value`` front-matter block delimited by ``---``."""
    if not raw.startswith("---"):
        return {}, raw
    end = raw.find("\n---", 3)
    if end == -1:
        return {}, raw
    meta: dict[str, str] = {}
    for line in raw[3:end].strip().splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    return meta, raw[end + 4 :].lstrip("\n")


def _split_long(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    blocks = [b for b in re.split(r"\n(?=\s*(?:[-*]|\d+\.)\s)|\n\s*\n", text) if b.strip()]
    parts: list[str] = []
    current = ""
    for block in blocks:
        if current and len(current) + len(block) + 1 > max_chars:
            parts.append(current.strip())
            current = ""
        current += block + "\n"
    if current.strip():
        parts.append(current.strip())
    return parts


def chunk_markdown(raw: str, fallback_id: str, max_chars: int = 1200) -> list[Chunk]:
    meta, body = parse_front_matter(raw)
    runbook_id = meta.get("id", fallback_id)
    title = meta.get("title", "")
    tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]

    sections: list[tuple[str, list[str]]] = []
    current_heading = "Overview"
    buffer: list[str] = []
    for line in body.splitlines():
        match = _HEADING_RE.match(line)
        if match and len(match.group(1)) <= 2:
            heading = match.group(2).strip()
            if len(match.group(1)) == 1:
                title = title or heading
                continue
            sections.append((current_heading, buffer))
            current_heading, buffer = heading, []
        else:
            buffer.append(line)
    sections.append((current_heading, buffer))

    chunks: list[Chunk] = []
    for heading, lines in sections:
        text = "\n".join(lines).strip()
        if not text:
            continue
        slug = slugify(heading)
        for part, piece in enumerate(_split_long(text, max_chars)):
            suffix = f"-p{part}" if part else ""
            chunks.append(
                Chunk(
                    chunk_id=f"{runbook_id}#{slug}{suffix}",
                    runbook_id=runbook_id,
                    title=title or runbook_id,
                    section=heading,
                    section_slug=slug,
                    text=piece,
                    service=meta.get("service", ""),
                    severity=meta.get("severity", ""),
                    tags=tags,
                    part=part,
                )
            )
    return chunks


def load_runbooks(runbook_dir: Path, max_chars: int = 1200) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(Path(runbook_dir).glob("*.md")):
        chunks.extend(chunk_markdown(path.read_text(encoding="utf-8"), path.stem, max_chars))
    if not chunks:
        raise FileNotFoundError(f"No markdown runbooks found in {runbook_dir}")
    return chunks
