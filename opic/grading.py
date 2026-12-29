"""Answer grading (PRD F2). Pure functions."""
import difflib
import re
from typing import NamedTuple


class Verdict(NamedTuple):
    correct: bool
    hint: str = ""


SPELLING = "철자 확인: 거의 맞았어요."
CLOSE = "표현이 비슷해요. 맞다고 생각하면 직접 정답 처리할 수 있어요."

# Particle that belongs to a "~" placeholder, e.g. the "에" of "~에 위치하다".
_PLACEHOLDER_PARTICLE = r"[~∼～〜]\s*(?:에게서|에서|에게|으로|에|을|를|와|과|로|이|가|의)?(?=\s|$)"
_PARENS = r"\([^()]*\)|（[^（）]*）|\[[^\[\]]*\]"
_ENDINGS = (
    (r"(합니다|해요|하다|하는|한|함|히)$", ""),
    (r"(됩니다|돼요|되다|되는|된|됨)$", "되"),
    (r"적(인|이다)$", "적"),
    (r"(?<=혼자)서$", ""),
    (r"(입니다|이다)$", ""),
    (r"(있는|있다|있음)$", "있"),
    (r"(는|은|의|다)$", ""),
)


def _split_meanings(text):
    """Split on commas and slashes that are not inside parentheses."""
    parts, depth, current = [], 0, ""
    for ch in text:
        depth += ch in "(（["
        depth -= ch in ")）]"
        if ch in ",，/;" and depth <= 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    parts.append(current)
    return [p for p in parts if p.strip()]


def _stem(text):
    text = re.sub(r"(을|를)(?=\s)", "", text.lower().strip())
    text = re.sub(r"[\W_]+", "", text)
    text = re.sub(r"하지(?=못|않)", "", text)
    text = re.sub(r"(할|될)수있", "가능", text)
    for pattern, repl in _ENDINGS:
        new = re.sub(pattern, repl, text)
        if new != text and len(new) >= 2:
            return new
    return text


def _ko_keys(part):
    """Every accepted spelling of one meaning."""
    variants = {re.sub(_PARENS, " ", part), re.sub(r"[()（）\[\]]", " ", part)}
    variants |= {re.sub(_PLACEHOLDER_PARTICLE, " ", v) for v in variants}
    # "A를 B보다 선호하다" may be answered as just "선호하다".
    variants |= {re.sub(r"(?<![A-Za-z])[AB](를|을|보다|에게|에|와|과)?(?![A-Za-z])", " ", v) for v in variants}
    return {k for k in map(_stem, variants) if k}


def meaning_keys(meaning):
    return set().union(*(_ko_keys(p) for p in _split_meanings(meaning)), set())


def grade_meaning(answer, meaning):
    """English to Korean."""
    keys = meaning_keys(meaning)
    if not re.sub(r"[\W_]+", "", answer):
        return Verdict(False)
    if _ko_keys(answer) & keys:
        return Verdict(True)
    parts = _split_meanings(answer)
    # Several meanings typed at once: all must be right, so listing guesses does not pay.
    if len(parts) > 1 and all(_ko_keys(p) & keys for p in parts):
        return Verdict(True)
    typed = _stem(answer)
    close = any(difflib.SequenceMatcher(None, typed, k).ratio() >= 0.7 for k in keys)
    return Verdict(False, CLOSE if close else "")


def _en_key(text, placeholder):
    words = re.sub(r"['’‘`]", "", text.lower())
    words = re.findall(r"[^\W_]+", words)
    if placeholder:
        words = [w for w in words if w not in ("a", "b")]
    for lead in ("to", "be"):
        if len(words) > 1 and words[0] == lead:
            words = words[1:]
    return "".join(words)


def _distance(a, b):
    """Edit distance where swapping two neighbouring letters counts once."""
    before, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i]
        for j, cb in enumerate(b, 1):
            cost = min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cost = min(cost, before[j - 2] + 1)
            row.append(cost)
        before, prev = prev, row
    return prev[-1]


def grade_term(answer, item, items):
    """Korean to English: any stored term sharing a meaning with `item` counts."""
    wanted = meaning_keys(item["meaning"])
    terms = [item["term"]] + [
        other["term"] for other in items
        if other["term"] != item["term"] and meaning_keys(other["meaning"]) & wanted
    ]
    hint = ""
    for term in terms:
        placeholder = bool(re.search(r"[~∼～〜]", term)) or all(
            re.search(rf"\b{x}\b", term) for x in "AB")
        typed, key = _en_key(answer, placeholder), _en_key(term, placeholder)
        if not typed:
            continue
        if typed == key:
            return Verdict(True)
        if len(key) >= 3 and _distance(typed, key) <= (1 if len(key) <= 4 else 2):
            hint = SPELLING
    return Verdict(False, hint)
