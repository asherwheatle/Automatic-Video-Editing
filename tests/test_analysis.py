import numpy as np
import pytest

from sermon_editor.bible import Bible, load_bible, tokens
from sermon_editor.captions import BOX, MAX_LINES, PAD, TEXT_SIZE, _font, build_captions, to_ass, wrap
from sermon_editor.media import SAMPLE_RATE, MediaError, parse_probe
from sermon_editor.transcribe import Word, split_at_quiet
from sermon_editor.trim import suggest_trim
from sermon_editor.verses import VerseFinder


@pytest.fixture(scope="module")
def finder():
    return VerseFinder(load_bible("bsb"))


def speak(text, start=0.0, step=0.35):
    """One `|` in the text is a pause of 10 s."""
    out, t = [], start
    for w in text.split():
        if w == "|":
            t += 10
            continue
        out.append(Word(w, t, t + 0.3, 0.9))
        t += step
    return out


WORD = ("The Word became flesh and made his dwelling among us we have seen his glory "
        "the glory of the one and only Son ")
FILLER = "and I was driving to work yesterday thinking about my family and the football game "
NIV_LIKE = ("For those who are led by the Spirit of God are the children of God. The Spirit you received "
            "does not make you slaves so that you live in fear again rather the Spirit you received "
            "brought about your adoption to sonship and by him we cry Abba Father ")


def readings(finder, text):
    passages, _ = finder.find(speak(text))
    return [p.ref for p in passages if p.is_reading]


def test_reading_in_a_different_translation(finder):
    assert readings(finder, FILLER + "Romans 8 verse 14 it says " + NIV_LIKE + FILLER) == ["Romans 8:14-15"]


def test_reading_without_a_reference(finder):
    text = WORD
    assert readings(finder, FILLER + text + FILLER) == ["John 1:14"]


def test_ordinary_speech_has_no_reading(finder):
    assert readings(finder, FILLER * 10) == []


def test_mention_is_not_a_reading(finder):
    passages, mentions = finder.find(speak(FILLER + "Titus 2:11 talks about grace " + FILLER))
    assert not [p for p in passages if p.is_reading]
    assert [m.ref for m in mentions] == ["Titus 2:11"]


def test_verse_number_after_a_different_mention(finder):
    text = ("1 Corinthians 3 verse 1 " + FILLER + "that is in Hebrews 5:11 " + FILLER
            + "let's keep reading verse 5 what after all is Apollos and what is Paul only servants "
              "through whom you came to believe as the Lord has assigned to each his task ")
    assert readings(finder, text) == ["1 Corinthians 3:5"]


def captions_for(finder, text):
    words = speak(text)
    passages, _ = finder.find(words)
    return build_captions([p for p in passages if p.is_reading], words)


def test_caption_hides_at_a_pause_and_returns(finder):
    caps = captions_for(finder, "John 1 verse 14 it reads The Word became flesh and made his dwelling among us "
                                "| we have seen his glory the glory of the one and only Son from the Father "
                                "full of grace and truth ")
    assert [c.ref for c in caps] == ["John 1:14", "John 1:14"]
    assert 5 < caps[1].start - caps[0].end < 8


def test_captions_do_not_overlap_and_text_is_exact(finder):
    chapter = load_bible("bsb").chapters["John", 1][:14]
    caps = captions_for(finder, "John 1 verse 1 it says " + " ".join(v.text for v in chapter))
    assert len(caps) > 3
    assert all(a.end <= b.start for a, b in zip(caps, caps[1:]))
    assert " ".join(c.text for c in caps) == " ".join(v.text for v in chapter)
    for c in caps:
        lines = wrap(c.text)
        assert len(lines) <= MAX_LINES
        assert all(_font(TEXT_SIZE).getlength(line) <= BOX[2] - BOX[0] - 2 * PAD for line in lines)


def test_ass_times_use_the_trim_offset(finder):
    caps = captions_for(finder, FILLER + "John 1 verse 14 " + WORD)
    first = to_ass(caps, offset=caps[0].start).split("Dialogue: ")[1]
    assert first.startswith("0,0:00:00.00,")


def test_trim_ignores_quiet_conversation():
    audio = np.random.default_rng(0).normal(0, 0.001, SAMPLE_RATE * 120).astype(np.float32)
    audio[30 * SAMPLE_RATE: 90 * SAMPLE_RATE] *= 100
    words = speak("word " * 40, 5) + speak("word " * 170, 30) + speak("word " * 40, 95)
    start, end = suggest_trim(words, audio)
    assert start == pytest.approx(29, abs=0.2)
    assert end == pytest.approx(91.5, abs=0.5)


def test_trim_without_speech_keeps_the_video():
    assert suggest_trim([], np.zeros(SAMPLE_RATE * 5, np.float32)) == (0.0, 5.0)


def test_probe_needs_sound():
    video = "Duration: 00:01:02.50, start: 0\n Stream #0:0: Video: h264, yuv420p, 1920x1080 [SAR 1:1], 29.97 fps"
    with pytest.raises(MediaError, match="audio"):
        parse_probe(video)
    info = parse_probe(video + "\n Stream #0:1: Audio: aac")
    assert (info.duration, info.width, info.height, info.fps) == (62.5, 1920, 1080, "30000/1001")


def test_probe_error_shows_the_ffmpeg_log():
    with pytest.raises(MediaError, match="Invalid data found"):
        parse_probe("x.mp4: Invalid data found when processing input")
    with pytest.raises(MediaError, match="no output"):
        parse_probe("")


def test_bible_file_without_verses(tmp_path):
    (tmp_path / "x.txt").write_text("nothing")
    with pytest.raises(ValueError):
        Bible.load(tmp_path / "x.txt")


def test_stems_agree():
    assert tokens("believes believed believing") == ["believ"] * 3


def test_pieces_are_cut_at_a_quiet_point():
    audio = np.ones(SAMPLE_RATE * 100, np.float32)
    audio[SAMPLE_RATE * 55: SAMPLE_RATE * 56] = 0
    a, cut, b = split_at_quiet(audio, 2)
    assert (a, b) == (0, len(audio))
    assert 55 <= cut / SAMPLE_RATE <= 56


def test_short_sound_is_split_safely():
    assert split_at_quiet(np.zeros(100, np.float32), 4) == [0, 100]


def test_licensed_bible_file_is_found(tmp_path, monkeypatch):
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "niv.txt").write_text("John 11:35\tsample text\n", "utf-8")
    monkeypatch.setattr("sermon_editor.bible.DATA", tmp_path)
    assert load_bible("NIV").verses[0].ref == "John 11:35"
    with pytest.raises(FileNotFoundError):
        load_bible("esv")


def test_short_quotation_without_a_reference_is_a_suggestion(finder):
    """From a real sermon: 1 Timothy 6:8 from memory."""
    text = " but if we have food and clothing we will be content with these "
    passages, _ = finder.find(speak(FILLER + text + FILLER))
    assert [(p.ref, p.is_reading) for p in passages] == [("1 Timothy 6:8", False)]


def test_short_unclear_verses_do_not_hide_a_reading(finder):
    """From a real sermon: the NIV words of verses 16 and 17 do not agree with the BSB."""
    text = (" first thessalonians five verse 14 we talked about that let's keep reading make sure that no one pays back "
            "wrong for wrong but always try to do what is good for the others and for everyone else rejoice always pray "
            "continually give thanks in all circumstances for this is God's will for you in Christ Jesus ")
    assert readings(finder, FILLER + text + FILLER) == ["1 Thessalonians 5:15-18"]
