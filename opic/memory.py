"""Memory rate, status and question weighting (PRD F3). Pure functions."""
import random
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

KST = timezone(timedelta(hours=9))
TS_FORMAT = "%Y-%m-%d %H:%M:%S"
RECENT = 5
MIN_HALF_LIFE = 0.5
MAX_HALF_LIFE = 60.0

UNSEEN, REVIEW, LEARNING, MASTERED = "미학습", "복습 필요", "학습 중", "암기 완료"
STATUSES = (UNSEEN, REVIEW, LEARNING, MASTERED)


class Stats(NamedTuple):
    rate: float  # 0-100
    half_life: float  # days, 0 until the first correct answer
    status: str
    count: int


def now_kst():
    return datetime.now(KST).replace(tzinfo=None)


def parse_ts(text):
    try:
        return datetime.fromisoformat(text.strip())
    except ValueError:
        # Excel rewrites timestamps as e.g. "2026-12-29 9:05" when a CSV is saved.
        for fmt in ("%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(text.strip(), fmt)
            except ValueError:
                pass
    return None


def _timeline(reviews):
    """(time, correct) pairs of the quiz reviews, oldest first."""
    pairs = [(parse_ts(r["ts"]), r["correct"] == "1") for r in reviews if r["mode"] != "compose"]
    return sorted((p for p in pairs if p[0] is not None), key=lambda p: p[0])


def item_stats(reviews, now):
    timeline = _timeline(reviews)
    if not timeline:
        return Stats(0.0, 0.0, UNSEEN, 0)
    half_life = 0.0
    grown_day = wrong_day = None
    day_cap = 0.0  # half-life before the first wrong answer of wrong_day
    for when, correct in timeline:
        day = when.date()
        if not correct:
            if wrong_day != day:
                wrong_day, day_cap = day, half_life
            if half_life:
                half_life = max(half_life / 2, MIN_HALF_LIFE)
        elif grown_day != day:
            grown = min(half_life * 2, MAX_HALF_LIFE) if half_life else 1.0
            if wrong_day == day and day_cap:
                grown = min(grown, day_cap)
            half_life, grown_day = grown, day
    recent = [c for _, c in timeline[-RECENT:]]
    elapsed = max((now - timeline[-1][0]).total_seconds() / 86400, 0.0)
    rate = 0.0
    if half_life:
        rate = 100 * sum(recent) / len(recent) * 2 ** (-elapsed / half_life)
    if rate < 60:
        status = REVIEW
    elif rate >= 80 and half_life >= 8:
        status = MASTERED
    else:
        status = LEARNING
    return Stats(rate, half_life, status, len(timeline))


def all_stats(item_ids, reviews, now):
    """Stats per existing item; reviews of deleted items are ignored."""
    grouped = {i: [] for i in item_ids}
    for review in reviews:
        if review["item_id"] in grouped:
            grouped[review["item_id"]].append(review)
    return {i: item_stats(rs, now) for i, rs in grouped.items()}


def average_rate(stats, item_ids):
    ids = list(item_ids)
    return sum(stats[i].rate for i in ids) / len(ids) if ids else 0.0


def quiz_reviews(item_ids, reviews):
    ids = set(item_ids)
    return [r for r in reviews if r["mode"] != "compose" and r["item_id"] in ids]


def daily_counts(item_ids, reviews, now, days=14):
    """[(date, solved)] for the last `days` days, oldest first."""
    counts = {(now - timedelta(days=d)).date(): 0 for d in range(days - 1, -1, -1)}
    for review in quiz_reviews(item_ids, reviews):
        when = parse_ts(review["ts"])
        if when is not None and when.date() in counts:
            counts[when.date()] += 1
    return list(counts.items())


def compose_accuracy(item_ids, reviews):
    """(correct, total) of the card composing reviews."""
    ids = set(item_ids)
    mine = [r for r in reviews if r["mode"] == "compose" and r["item_id"] in ids]
    return sum(r["correct"] == "1" for r in mine), len(mine)


def weight(stats):
    return 0.1 + (1 - stats.rate / 100)


def weighted_sample(item_ids, stats, k, rng=random):
    """Sample without replacement; weak and unseen items come up more often."""
    keyed = sorted(item_ids, key=lambda i: rng.random() ** (1 / weight(stats[i])), reverse=True)
    return keyed[:k]
