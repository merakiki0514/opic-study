import random
from datetime import datetime, timedelta

import pytest

from opic import compose, grading, memory
from opic.grading import grade_meaning, grade_term

NOW = datetime(2026, 3, 20, 12)


def review(days_ago, correct, mode="en2ko", item_id="x", hour=12):
    when = (NOW - timedelta(days=days_ago)).replace(hour=hour)
    return {"ts": when.strftime(memory.TS_FORMAT), "correct": str(int(correct)),
            "mode": mode, "item_id": item_id, "id": "r"}


def stats(*reviews):
    return memory.item_stats(list(reviews), NOW)


def test_unseen_and_compose_ignored():
    assert stats().status == memory.UNSEEN
    assert stats(review(0, True, "compose")).status == memory.UNSEEN


def test_half_life_growth_and_decay():
    assert stats(review(1, True)).half_life == 1
    assert stats(review(1, True)).rate == pytest.approx(50)
    assert stats(review(2, True), review(1, True)).half_life == 2
    assert stats(review(2, True), review(1, False)).half_life == 0.5
    assert stats(*[review(d, True) for d in range(12, 0, -1)]).half_life == 60


def test_same_day_grows_once():
    assert stats(*[review(0, True, hour=h) for h in (8, 9, 10)]).half_life == 1


@pytest.mark.parametrize("earlier", [1, 2, 3, 4])
def test_correct_after_wrong_same_day_never_beats_before(earlier):
    history = [review(d, True) for d in range(earlier + 1, 1, -1)]
    history += [review(10, False)] if earlier == 1 else []
    before = stats(*history).half_life
    after = stats(*history, review(0, False, hour=9), review(0, True, hour=10)).half_life
    assert after <= before


def test_floor_case_after_wrong_same_day():
    history = [review(3, True), review(2, False)]
    assert stats(*history, review(0, False, hour=9), review(0, True, hour=10)).half_life == 0.5


def test_recent_five_and_status():
    old_wrong = [review(30, False)]
    good = [review(d, True) for d in (20, 16, 12, 8, 0)]
    s = stats(*old_wrong, *good)
    assert s.rate == pytest.approx(100) and s.status == memory.MASTERED
    assert stats(review(0, True)).status == memory.LEARNING
    assert stats(review(0, False)).status == memory.REVIEW


def test_aggregates():
    reviews = [review(0, True, item_id="a"), review(0, True, "compose", "a"),
               review(1, True, item_id="deleted"), review(1, False, "compose", "deleted")]
    all_ = memory.all_stats(["a", "b"], reviews, NOW)
    assert memory.average_rate(all_, ["a", "b"]) == pytest.approx(50)
    daily = memory.daily_counts(["a", "b"], reviews, NOW)
    assert len(daily) == 14 and daily[-1][1] == 1 and daily[-2][1] == 0
    assert memory.compose_accuracy(["a", "b"], reviews) == (1, 1)


def test_weighted_sample():
    all_ = {"weak": memory.Stats(0, 0, "", 0), "strong": memory.Stats(100, 60, "", 1)}
    rng = random.Random(1)
    firsts = [memory.weighted_sample(list(all_), all_, 1, rng)[0] for _ in range(500)]
    assert firsts.count("weak") > 400
    assert sorted(memory.weighted_sample(list(all_), all_, 10, rng)) == ["strong", "weak"]


@pytest.mark.parametrize("answer,meaning", [
    ("위치하다", "~에 위치하다"), ("~에 위치하다", "~에 위치하다"), ("가깝다", "~와 가깝다"),
    ("배치", "구조, 배치"), ("배치, 구조", "구조, 배치"), ("지저분하다", "지저분한"),
    ("입어보다", "(옷 등을) 입어보다"), ("끊다", "(완전히) 끊다, 없애다"),
    ("완전히 끊다", "(완전히) 끊다, 없애다"), ("포함되다", "포함되다"),
    ("접근할 수 있다", "~에 접근 가능하다, 이용 가능하다"), ("문제 해결하다", "문제를 해결하다"),
    ("선호하다", "A를 B보다 선호하다"), ("떠올리게 하다", "~에게 ~을 떠올리게 하다"),
    ("감동적", "감동적인"), ("감동적이다", "감동적인"), ("혼자서", "혼자"), ("혼자", "혼자서"),
    ("인기있는.", "인기 있는"), ("중고", "중고의"), ("예상하지 못한", "예상 못한"),
])
def test_meaning_accepted(answer, meaning):
    assert grade_meaning(answer, meaning).correct


@pytest.mark.parametrize("answer,meaning", [
    ("비감동적", "감동적인"), ("순", "순서"), ("", "동네"), ("  . ", "동네"), ("~", "~에 대한"), ("멀다", "~와 가깝다"), ("가깝다", "~와 멀다"),
    ("사용 가능한", "재사용 가능한"), ("재사용 가능한", "사용 가능한"), ("불가능한", "가능한"),
    ("친절하지 않은", "친절한"), ("쓴", "신"), ("가깝다, 멀다", "~와 가깝다"), ("반품하다", "환불받다"),
])
def test_meaning_rejected(answer, meaning):
    assert not grade_meaning(answer, meaning).correct


ITEMS = [
    {"term": "go with", "meaning": "~을 선택하다, 고르다"},
    {"term": "go for", "meaning": "(선택해서) 고르다"},
    {"term": "remind ~ of ~", "meaning": "~에게 ~을 떠올리게 하다"},
    {"term": "prefer A over B", "meaning": "A를 B보다 선호하다"},
    {"term": "be located in", "meaning": "~에 위치하다"},
    {"term": "well-made", "meaning": "잘 만들어진"},
    {"term": "get a refund", "meaning": "환불받다"},
]


@pytest.mark.parametrize("answer,index", [
    ("go with", 0), ("Go  For.", 0), ("go with", 1), ("remind of", 2), ("remind ~ of ~", 2),
    ("remind A of B", 2), ("prefer over", 3), ("prefer A over B", 3), ("located in", 4),
    ("to be located in", 4), ("well made", 5), ("Wellmade!", 5), ("get a refund", 6),
])
def test_term_accepted(answer, index):
    assert grade_term(answer, ITEMS[index], ITEMS).correct


def test_term_rejected_and_spelling_hint():
    verdict = grade_term("be locaed in", ITEMS[4], ITEMS)
    assert not verdict.correct and verdict.hint == grading.SPELLING
    assert grade_term("recieve", {"term": "receive", "meaning": "받다"}, []).hint == grading.SPELLING
    assert grade_term("", ITEMS[0], ITEMS) == grading.Verdict(False)
    assert not grade_term("get refund", ITEMS[6], ITEMS).correct


SENTENCE = "When I look back on those days, I realize how much my taste has changed."


def test_words():
    assert compose.words("The cat, I'm sure.") == ["the", "cat", "I'm", "sure"]
    assert compose.words("I'd like it!")[0] == "I'd"
    assert compose.words("It's fine.")[0] == "it's"


@pytest.mark.parametrize("seed", range(30))
def test_cards(seed):
    rng = random.Random(seed)
    easy = compose.make_cards(SENTENCE, compose.EASY, rng=rng)
    assert len(easy) <= 8 and not compose.grade(easy, SENTENCE)
    hard = compose.make_cards(SENTENCE, compose.HARD, ["Some parks are busy."], rng)
    real = compose.words(SENTENCE)
    assert len(hard) == len(real) + 2
    extra = list(hard)
    for word in real:
        extra.remove(word)
    assert {w.lower() for w in extra} <= {"some", "parks", "are", "busy"}
    assert [w for w in hard if w not in extra] != real
    two = compose.make_cards("Stop now.", compose.HARD, rng=rng)
    assert two == ["now", "stop"]


def test_grade_joined_text():
    assert compose.grade(["the dog saw", "THE cat"], "The dog saw the cat.")
    assert not compose.grade(["the cat"], "The dog saw the cat.")
    assert not compose.grade([], "Hi there.")
