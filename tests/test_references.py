import pytest

from sermon_editor.bible import load_bible
from sermon_editor.references import BOOKS, find_mentions, number


def refs(text):
    return [m.ref for m in find_mentions(text.split())]


@pytest.mark.parametrize("spoken, expected", [
    ("turn to 1 Corinthians chapter 1 verse 10 today", ["1 Corinthians 1:10"]),
    ("First Corinthians chapter one, verse ten", ["1 Corinthians 1:10"]),
    ("continue in John 8, 35, 36. It says", ["John 8:35-36"]),
    ("Matthew 13:44 through 45", ["Matthew 13:44-45"]),
    ("Hebrews 12.6 says", ["Hebrews 12:6"]),
    ("In Romans chapter twenty-one verse 3", ["Romans 21:3"]),
    ("Galatians 4, verse 7", ["Galatians 4:7"]),
])
def test_full_reference(spoken, expected):
    assert refs(spoken) == expected


def test_later_verse_uses_the_last_chapter():
    assert refs("1 Corinthians 3 verse 1 text here and verse 5 says") == [
        "1 Corinthians 3:1", "1 Corinthians 3:5"]


def test_book_without_chapter():
    assert refs("Go to Proverbs. Verse 15, the way of fools") == ["Proverbs", "Proverbs verse 15"]


def test_names_of_persons_are_not_references():
    assert refs("John testified about him and Mark and James said one thing") == []


def test_new_book_clears_the_chapter():
    assert refs("John 8 and then Proverbs verse 15") == [
        "John 8", "Proverbs", "Proverbs verse 15"]


def test_word_positions():
    m = find_mentions("now go to John 1 verse 14 please".split())[0]
    assert (m.word, m.end_word) == (3, 6)


@pytest.mark.parametrize("text, value", [("seventeen", 17), ("forty five", 45), ("9", 9)])
def test_number(text, value):
    assert number(text) == value


def test_book_names_agree_with_the_bible_file():
    assert load_bible("bsb").books == BOOKS
