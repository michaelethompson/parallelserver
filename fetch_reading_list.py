"""Download every passage in a reading-list text file (default NRSVUE) into one Markdown file."""
from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

import requests

from get_texts import (
    BOOK_OSIS_CODES,
    PassageRequest,
    extract_range_paragraphs,
    fetch_page,
    format_result,
    parse_reference,
    passage_url,
)

WHOLE_CHAPTER_END = 200
SECTION_HEADINGS = {"From the Old Testament", "From the New Testament", "The Gospel"}


def normalize(text: str) -> str:
    return text.replace("–", "-").replace("—", "-")


def parse_line(line: str) -> list[str]:
    """Return normalized references ('Book C:V-V') for a list entry, ignoring 'see also' and notes."""
    line = normalize(line.split("(")[0] if "(" in line else line)
    line = re.split(r";\s*see also", line)[0].strip()
    match = re.match(r"^((?:[123] )?[A-Za-z]+(?: [A-Za-z]+)*)\s+(\d.*)$", line)
    if not match or match.group(1) not in BOOK_OSIS_CODES:
        return []
    book, rest = match.groups()
    refs = []
    for part in rest.split(";"):
        part = part.strip()
        if not part:
            continue
        refs.append(f"{book} {part}" if ":" in part else f"{book} {part}:1-{WHOLE_CHAPTER_END}")
    return refs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", default="healing_service_bible_readings.txt")
    parser.add_argument("--translation", default="NRSVUE")
    parser.add_argument("--output", default="healing_service_readings_nrsvue.md")
    args = parser.parse_args()

    sections = ["# Healing Service Bible Readings (" + args.translation + ")"]
    seen: set[str] = set()
    for line in Path(args.input).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line in SECTION_HEADINGS:
            sections.append(f"# {line}")
            continue
        for ref_text in parse_line(line):
            if ref_text in seen:
                continue
            seen.add(ref_text)
            try:
                reference = parse_reference(ref_text)
                paragraphs: list[str] = []
                for rng in reference.ranges:
                    sub = PassageRequest(reference.book, reference.chapter, (rng,))
                    paragraphs.extend(
                        extract_range_paragraphs(
                            fetch_page(passage_url(sub, args.translation)), sub, rng, args.translation
                        )
                    )
                if not paragraphs:
                    raise ValueError("No verses found.")
                section = format_result(reference, args.translation, paragraphs)
                section = section.replace(f"{reference.chapter}:1-{WHOLE_CHAPTER_END}", f"{reference.chapter}")
                print("OK  ", ref_text)
            except (requests.RequestException, ValueError) as error:
                section = f"## {ref_text} — unavailable\n\n{error}"
                print("FAIL", ref_text, error)
            sections.append(section)
            time.sleep(0.5)

    Path(args.output).write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
