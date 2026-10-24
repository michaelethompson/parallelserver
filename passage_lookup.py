"""Parse passage selections and render BibleGateway results across chapter boundaries."""
import re
from html import escape
from urllib.parse import urlencode

from get_texts import BOOK_OSIS_CODES, BASE_URL, clean_text, fetch_page, VERSE_CLASS

BOOKS = dict(BOOK_OSIS_CODES, **{
    'Wisdom of Solomon': 'Wis', 'Sirach': 'Sir', 'Tobit': 'Tob',
    'Judith': 'Jdt', 'Baruch': 'Bar', '1 Maccabees': '1Macc',
    '2 Maccabees': '2Macc', '1 Esdras': '1Esd', '2 Esdras': '2Esd',
    'Prayer of Manasseh': 'PrMan', 'Susanna': 'Sus', 'Bel and the Dragon': 'Bel',
})
ALIASES = {name.lower(): name for name in BOOKS}
ALIASES.update({code.lower(): name for name, code in BOOKS.items()})
ALIASES.update({'psalm': 'Psalms', 'song of songs': 'Song of Solomon', 'wisdom': 'Wisdom of Solomon', 'ecclesiasticus': 'Sirach'})
NT_BOOKS = set(list(BOOK_OSIS_CODES)[39:])


def parse_passages(text):
    text = text.strip().replace('–', '-').replace('—', '-')
    if not text or len(text) > 500:
        raise ValueError('Enter a passage, such as John 3:16-21 or Psalm 23.')
    text = re.sub(r'\(([^()]*)\)', lambda m: '(' + re.sub(r',\s*', '), (', m[1]) + ')', text)
    selections = []
    book = None
    chapter = None
    for token in re.split(r'[,;]', text):
        token = token.strip()
        optional = token.startswith('(') and token.endswith(')')
        # Lectionary notation can place parentheses after the chapter (John 1:(1-9)).
        if token.count('(') != token.count(')') or token.count('(') > 1:
            raise ValueError('Unbalanced parentheses in passage.')
        optional = optional or '(' in token
        token = token.replace('(', '').replace(')', '')
        match = re.fullmatch(r'(?:(.+?)\s+)?(\d+)[a-z]?(?::(\d+)[a-z]?)?(?:-(\d+)(?::(\d+)[a-z]?)?)?[a-z]?', token, re.I)
        if not match:
            raise ValueError('Use a book and chapter or verses, such as John 3:16-21; 4:1-6.')
        raw_book, first, verse, last, last_verse = match.groups()
        if raw_book:
            book = ALIASES.get(raw_book.lower())
            chapter = None
            if not book:
                raise ValueError(f'Unknown Bible book: {raw_book}. Use its full name.')
        if book is None:
            raise ValueError('Start the passage with a Bible book name.')
        if verse:
            start = (int(first), int(verse))
            end = (int(last), int(last_verse)) if last_verse else (int(first), int(last or verse))
            query = f'{book} {first}:{verse}' + (f'-{last}' + (f':{last_verse}' if last_verse else '') if last else '')
            chapter = end[0]
        elif chapter is not None and not raw_book:
            start, end = (chapter, int(first)), (chapter, int(last or first))
            query = f'{book} {chapter}:{first}' + (f'-{last}' if last else '')
        else:
            if last_verse:
                raise ValueError('A chapter range cannot end with a verse unless it starts with one.')
            start, end = (int(first), 1), (int(last or first), 999)
            query = f'{book} {first}' + (f'-{last}' if last else '')
        if min(*start, *end) < 1 or end < start or end[0] > 150 or (start[1] > 176 or (end[1] != 999 and end[1] > 176)):
            raise ValueError('Invalid chapter or verse range.')
        selections.append((book, start, end, query, optional))
    return selections


def passage_paragraphs(selections, translation):
    paragraphs = []
    for book, start, end, query, optional in selections:
        soup = fetch_page(BASE_URL + '?' + urlencode({'search': query, 'version': translation}))
        column = soup.select_one(f'.passage-col[data-translation="{translation}"]')
        if column is None:
            raise ValueError(f'Passage unavailable in {translation}: {query}.')
        found = []
        seen = set()
        coverage = []
        for paragraph in column.select('.passage-text p'):
            pieces = []
            for span in paragraph.select('span.text'):
                matches = [VERSE_CLASS.fullmatch(c) for c in span.get('class', [])]
                match = next((m for m in matches if m and m['book'] == BOOKS[book]), None)
                if not match:
                    continue
                position = (int(match['chapter']), int(match['start']))
                finish = (int(match['chapter_end'] or match['chapter']), int(match['end'] or match['start']))
                if finish < start or position > end:
                    continue
                text = clean_text(span)
                if not text:
                    continue
                label = f'{position[0]}:{position[1]}' if start[0] != end[0] else str(position[1])
                if finish != position:
                    label += '-' + str(finish[1])
                pieces.append(('' if position in seen else f'<sup>{label}</sup> ') + escape(text))
                seen.add(position)
                coverage.append((position, finish))
            if pieces:
                found.append(' '.join(pieces))
        endpoints = [start] + ([end] if end[1] != 999 else [])
        if not found or any(not any(lo <= point <= hi for lo, hi in coverage) for point in endpoints):
            raise ValueError(f'No verses found for {query} in {translation}. Check the reference.')
        paragraphs.extend(f'[{p}]' if optional else p for p in found)
    return paragraphs
