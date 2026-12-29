"""Card building and grading for sentence composing (PRD F4). Pure functions."""
import math
import random

EASY, HARD = "쉬움", "어려움"
MAX_EASY_CARDS = 8
DISTRACTORS = 2


def words(sentence):
    """Words of a sentence without punctuation, first word lowercased unless it is "I"."""
    tokens = [t.lstrip("\"'“‘(").rstrip(".,!?;:\"”)…") for t in sentence.split()]
    tokens = [t for t in tokens if t]
    if tokens and tokens[0].replace("’", "'").split("'")[0] != "I":
        tokens[0] = tokens[0][0].lower() + tokens[0][1:]
    return tokens


def _chunks(tokens):
    n = len(tokens)
    count = min(MAX_EASY_CARDS, max(math.ceil(n / 2), min(n, 4)))
    cuts = [round(i * n / count) for i in range(count + 1)]
    return [" ".join(tokens[a:b]) for a, b in zip(cuts, cuts[1:])]


def make_cards(sentence, level, other_sentences=(), rng=random):
    """Shuffled card texts for `sentence`."""
    tokens = words(sentence)
    real = _chunks(tokens) if level == EASY else tokens
    fakes = []
    if level == HARD:
        used = {t.lower() for t in tokens}
        pool = {}
        for other in other_sentences:
            for word in words(other):
                if word.lower() not in used:
                    pool.setdefault(word.lower(), word)
        fakes = rng.sample(sorted(pool.values()), min(DISTRACTORS, len(pool)))
    cards = [(c, True) for c in real] + [(c, False) for c in fakes]

    def solved(order):
        return [c.lower() for c, is_real in order if is_real] == [c.lower() for c in real]

    if len({c.lower() for c in real}) > 1:
        rng.shuffle(cards)
        for _ in range(20):
            if not solved(cards):
                break
            rng.shuffle(cards)
        if solved(cards):  # deterministic fallback: move the first real card to the end
            first = next(i for i, (_, is_real) in enumerate(cards) if is_real)
            cards.append(cards.pop(first))
    return [c for c, _ in cards]


def grade(chosen, sentence):
    """Compare the joined text, so identical cards are interchangeable."""
    return " ".join(words(" ".join(chosen))).lower() == " ".join(words(sentence)).lower()
