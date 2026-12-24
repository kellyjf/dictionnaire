"""Conservative checks for Robert OCR rows before generating examples."""
import re


def flags(construction, text, confidence):
    if construction == 'Remarque' or re.match(r'^REM\b', text):
        return ['editorial']
    issues = []
    if re.search(r'[·+;:]|\.\s|\s[-–—]\s', text):
        issues.append('separator')
    if not any(c.isalpha() for c in text) or re.search(r'[^\w ’\u0027().,/-]', text):
        issues.append('symbols')
    if text.count('(') != text.count(')'):
        issues.append('brackets')
    if len(text) > 45 or len(text.split()) > 8:
        issues.append('length')
    if confidence < 80:
        issues.append('confidence')
    return issues


def heading(lemma, text):
    return bool(re.fullmatch(r"(?:avec |sans |en |au |aux |pour |dans |sur |de |à |sous |par |d['’])"
                             r"(?:(?:la|le|les|un|une|des) |l['’])?"
                             + re.escape(lemma) + r"s?(?: \+ ?adj)?", text))
