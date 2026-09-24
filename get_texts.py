from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup, Tag


TRANSLATIONS = ("NET", "NRSVUE", "MSG", "NTFE")
TRANSLATION_INFO = {
    "NET": {
        "name": "New English Translation",
        "copyright": (
            "Scripture quoted by permission. Quotations designated (NET) are from the "
            "NET Bible\u00ae copyright \u00a91996, 2019 by Biblical Studies Press, L.L.C. "
            "http://netbible.com All rights reserved."
        ),
    },
    "NRSVUE": {
        "name": "New Revised Standard Version, Updated Edition",
        "copyright": (
            "New Revised Standard Version, Updated Edition, \u00a9 2021 National Council of "
            "Churches of Christ in the United States of America. Used by permission. "
            "All rights reserved worldwide."
        ),
    },
    "MSG": {
        "name": "The Message",
        "copyright": (
            "Scripture taken from THE MESSAGE. Copyright \u00a9 1993, 1994, 1995, 1996, 2000, "
            "2001, 2002. Used by permission of NavPress. All rights reserved. Represented "
            "by Tyndale House Publishers, Inc."
        ),
    },
    "NTFE": {
        "name": "The New Testament for Everyone",
        "copyright": (
            "Scripture quotations from The New Testament for Everyone are copyright "
            "\u00a9 Nicholas Thomas Wright 2011."
        ),
    },
}
BASE_URL = "https://www.biblegateway.com/passage/"
BOOK_OSIS_CODES = {
    "Genesis": "Gen",
    "Exodus": "Exod",
    "Leviticus": "Lev",
    "Numbers": "Num",
    "Deuteronomy": "Deut",
    "Joshua": "Josh",
    "Judges": "Judg",
    "Ruth": "Ruth",
    "1 Samuel": "1Sam",
    "2 Samuel": "2Sam",
    "1 Kings": "1Kgs",
    "2 Kings": "2Kgs",
    "1 Chronicles": "1Chr",
    "2 Chronicles": "2Chr",
    "Ezra": "Ezra",
    "Nehemiah": "Neh",
    "Esther": "Esth",
    "Job": "Job",
    "Psalms": "Ps",
    "Proverbs": "Prov",
    "Ecclesiastes": "Eccl",
    "Song of Solomon": "Song",
    "Isaiah": "Isa",
    "Jeremiah": "Jer",
    "Lamentations": "Lam",
    "Ezekiel": "Ezek",
    "Daniel": "Dan",
    "Hosea": "Hos",
    "Joel": "Joel",
    "Amos": "Amos",
    "Obadiah": "Obad",
    "Jonah": "Jonah",
    "Micah": "Mic",
    "Nahum": "Nah",
    "Habakkuk": "Hab",
    "Zephaniah": "Zeph",
    "Haggai": "Hag",
    "Zechariah": "Zech",
    "Malachi": "Mal",
    "Matthew": "Matt",
    "Mark": "Mark",
    "Luke": "Luke",
    "John": "John",
    "Acts": "Acts",
    "Romans": "Rom",
    "1 Corinthians": "1Cor",
    "2 Corinthians": "2Cor",
    "Galatians": "Gal",
    "Ephesians": "Eph",
    "Philippians": "Phil",
    "Colossians": "Col",
    "1 Thessalonians": "1Thess",
    "2 Thessalonians": "2Thess",
    "1 Timothy": "1Tim",
    "2 Timothy": "2Tim",
    "Titus": "Titus",
    "Philemon": "Phlm",
    "Hebrews": "Heb",
    "James": "Jas",
    "1 Peter": "1Pet",
    "2 Peter": "2Pet",
    "1 John": "1John",
    "2 John": "2John",
    "3 John": "3John",
    "Jude": "Jude",
    "Revelation": "Rev",
}
VERSE_CLASS = re.compile(r"^(?P<book>[A-Za-z0-9]+)-(?P<chapter>\d+)-(?P<start>\d+)"
                         r"(?:-(?P<book_end>[A-Za-z0-9]+)-(?P<chapter_end>\d+)-(?P<end>\d+))?$")


@dataclass(frozen=True)
class VerseRange:
    start: int
    end: int
    optional: bool = False

    @property
    def display(self) -> str:
        value = str(self.start) if self.start == self.end else f"{self.start}-{self.end}"
        return f"({value})" if self.optional else value


@dataclass(frozen=True)
class PassageRequest:
    book: str
    chapter: int
    ranges: tuple[VerseRange, ...]

    @property
    def display(self) -> str:
        return f"{self.book} {self.chapter}:" + ", ".join(
            verse_range.display for verse_range in self.ranges
        )

    @property
    def search_display(self) -> str:
        return f"{self.book} {self.chapter}:" + ",".join(
            verse_range.display.strip("()") for verse_range in self.ranges
        )

    @property
    def osis_book(self) -> str:
        return BOOK_OSIS_CODES.get(self.book, self.book)


def parse_reference(reference: str) -> PassageRequest:
    match = re.fullmatch(r"(.+?)\s+(\d+)\s*:\s*(.+)", reference.strip())
    if match is None:
        raise ValueError("Reference must look like 'Exodus 12:1-14'.")

    ranges: list[VerseRange] = []
    for raw_range in match.group(3).split(","):
        range_match = re.fullmatch(
            r"\s*(\()?\s*(\d+)[a-z]?\s*(?:-\s*(\d+)[a-z]?)?\s*(\))?\s*",
            raw_range,
            flags=re.IGNORECASE,
        )
        if range_match is None or bool(range_match.group(1)) != bool(range_match.group(4)):
            raise ValueError("Reference contains an invalid verse range.")
        start = int(range_match.group(2))
        end = int(range_match.group(3) or start)
        if end < start:
            raise ValueError("A verse range cannot end before it starts.")
        ranges.append(VerseRange(start, end, bool(range_match.group(1))))

    if not ranges:
        raise ValueError("Reference must contain at least one verse range.")
    return PassageRequest(match.group(1).strip(), int(match.group(2)), tuple(ranges))


def passage_url(reference: PassageRequest, translation: str) -> str:
    return f"{BASE_URL}?search={quote(reference.search_display)}&version={quote(translation)}"


def fetch_page(url: str) -> BeautifulSoup:
    response = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; passage-extractor/1.0)"},
        timeout=30,
    )
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def verse_range(node: Tag, reference: PassageRequest) -> tuple[int, int] | None:
    prefix = f"{reference.osis_book}-{reference.chapter}-"
    for class_name in node.get("class", []):
        if not class_name.startswith(prefix):
            continue
        match = VERSE_CLASS.fullmatch(class_name)
        if match is None:
            continue
        start = int(match.group("start"))
        end = int(match.group("end") or start)
        return start, end
    return None


def clean_text(node: Tag) -> str:
    copy = BeautifulSoup(str(node), "html.parser")
    for unwanted in copy.select("sup, .footnote, .crossreference"):
        unwanted.decompose()
    return " ".join(copy.get_text(" ", strip=True).split())


def extract_range_paragraphs(
    soup: BeautifulSoup,
    reference: PassageRequest,
    verse_range_request: VerseRange,
    translation: str,
) -> list[str]:
    column = soup.select_one(f'.passage-col[data-translation="{translation}"]')
    if column is None:
        raise ValueError(f"No passage result found for {translation}.")

    paragraphs: list[str] = []
    last_verse: int | None = None
    for paragraph in column.select(".passage-text p"):
        pieces: list[str] = []
        paragraph_start_verse: int | None = None
        for span in paragraph.select("span.text"):
            span_range = verse_range(span, reference)
            if span_range is None:
                continue
            start, end = span_range
            if start < verse_range_request.start or end > verse_range_request.end:
                continue
            text = clean_text(span)
            if not text:
                continue
            if paragraph_start_verse is None:
                paragraph_start_verse = start
            label = str(start) if start == end else f"{start}-{end}"
            verse_label = "" if last_verse == start else f"<sup>{label}</sup> "
            pieces.append(f"{verse_label}{text}")
            last_verse = end
        if pieces:
            paragraph_text = " ".join(pieces)
            if paragraph_start_verse == last_verse and paragraphs and not paragraph_text.startswith("<sup>"):
                paragraphs[-1] += " " + paragraph_text
            else:
                paragraphs.append(paragraph_text)
    if verse_range_request.optional:
        paragraphs = [f"[{paragraph}]" for paragraph in paragraphs]
    return paragraphs


def format_result(reference: PassageRequest, translation: str, paragraphs: Iterable[str]) -> str:
    heading = f"## {translation} — {reference.display}"
    return heading + "\n\n" + "\n\n".join(paragraphs)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", nargs="?", default="Exodus 12:1-14")
    parser.add_argument("--translations", nargs="+", choices=TRANSLATIONS, default=TRANSLATIONS)
    parser.add_argument("--output", default="passages.md", help="Markdown file to create.")
    args = parser.parse_args()
    reference = parse_reference(args.reference)

    sections: list[str] = [f"# {reference.display}"]
    for translation in args.translations:
        try:
            paragraphs: list[str] = []
            for verse_range_request in reference.ranges:
                range_reference = PassageRequest(
                    reference.book, reference.chapter, (verse_range_request,)
                )
                paragraphs.extend(
                    extract_range_paragraphs(
                        fetch_page(passage_url(range_reference, translation)),
                        range_reference,
                        verse_range_request,
                        translation,
                    )
                )
            sections.append(format_result(reference, translation, paragraphs))
        except (requests.RequestException, ValueError) as error:
            sections.append(f"## {translation} — unavailable\n\n{error}")

    Path(args.output).write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()