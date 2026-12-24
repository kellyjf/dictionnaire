"""Shared sentence boundaries and emphasis for the browser and booklet."""
import re


def lemma(label):
    return label.partition(' (')[0]


def summary_runs(text, terms, english=False):
    """Give contrasts separate reading lines without modifying the stored prose."""
    if not text or not text.strip():
        return
    names = {lemma(word).strip() for word in terms if lemma(word).strip()}
    if english:
        names = {name for name in names if name.casefold() not in {'a', 'an', 'the', 'i'}}
    alternatives = '|'.join(re.escape(name.replace("’", "'")).replace("'", "['’]")
                            for name in sorted(names, key=len, reverse=True))
    pattern = r'«[^»]*»|“[^”]*”|"[^"]*"|(?<=:)\s+[^«“"\s].*'
    if alternatives:
        pattern += r'|(?<![\w-])(?:' + alternatives + r')(?![\w-])'
    tokens = re.compile(pattern, re.I)
    paragraphs = []
    # Start a new thought after sentence punctuation, including punctuation
    # inside closing guillemets. Keep quoted passages and hard line breaks intact.
    for line in text.splitlines():
        start = 0
        for match in re.finditer(r'«[^»]*»|[.!?](?:[”"])?', line):
            end = match.end()
            if match.group().startswith('«') and not match.group()[:-1].rstrip().endswith(('.', '!', '?')):
                continue
            following = line[end:].lstrip()
            if end < len(line) and line[end].isspace() and following[:1].isupper():
                paragraphs.append(line[start:end].strip())
                start = end
        if line[start:].strip():
            paragraphs.append(line[start:].strip())

    # Member explanations typically start with the headword, sometimes after an article.
    entries = []
    for paragraph in paragraphs:
        chunks = []
        seen = set()
        member = None

        start = 0
        for match in tokens.finditer(paragraph):
            chunks.append(('text', paragraph[start:match.start()]))
            start = match.end()
            word = match.group()
            if word.startswith(('«', '“', '"')) or word[0].isspace():
                chunks.append(('quote', word))
            elif word.casefold() not in seen:
                if re.fullmatch(r"(?:(?:un|une|le|la|les|des|the|a|an) +|l['’])?",
                                paragraph[:match.start()], re.I):
                    member = word.casefold()
                seen.add(word.casefold())
                chunks.append(('term', word))
            else:
                chunks.append(('text', word))
        chunks.append(('text', paragraph[start:]))
        entries.append((member, chunks))
    listed = len({member for member, _ in entries if member}) > 1
    for member, chunks in entries:
        yield listed and bool(member), chunks
