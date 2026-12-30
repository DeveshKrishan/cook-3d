from pathlib import Path

from pipeline.highlighted_subtitles import (
    FONT_PATH,
    KEYWORD_GREEN,
    KEYWORD_YELLOW,
    TEXT_COLOR,
    VOTE_A_COLOR,
    VOTE_B_COLOR,
    _display_word,
    _rechunk_words,
    caption_word_color,
    render_highlighted_text,
    segment_words,
)
from pipeline.tts import words_to_segments


def test_words_to_segments_keeps_timings():
    words = [
        {"word": "Boil", "start": 0.0, "end": 0.3},
        {"word": "salted", "start": 0.3, "end": 0.6},
        {"word": "water.", "start": 0.6, "end": 0.9},
    ]
    segments = words_to_segments(words)
    assert len(segments) == 1
    assert segments[0]["start"] == 0.0
    assert segments[0]["end"] == 0.9
    assert segment_words(segments[0])[0]["word"] == "boil"


def test_rechunk_respects_four_word_cap():
    words = [
        {"word": f"word{i}", "start": i * 0.2, "end": i * 0.2 + 0.2}
        for i in range(9)
    ]
    groups = _rechunk_words([( {"words": words, "text": "", "start": 0, "end": 2}, words)], 4, 900, 72)
    assert groups
    assert all(len(group) <= 4 for group in groups)


def test_display_word_is_uppercase_tiktok_style():
    assert _display_word("pasta.") == "PASTA"
    assert _display_word("garlic,") == "GARLIC"


def test_caption_font_is_montserrat_extrabold():
    assert Path(FONT_PATH).name == "Montserrat-ExtraBold.ttf"
    assert Path(FONT_PATH).exists()


def test_rendered_caption_is_uppercase_with_shadow():
    image, bbox = render_highlighted_text(["TASTE", "IT"], 0, 72, 900)
    assert image.mode == "RGBA"
    assert bbox is not None
    pixels = list(image.getdata())
    assert any(pixel[3] > 0 and pixel[0] > 200 for pixel in pixels)
    assert any(pixel[3] > 0 and pixel[0] < 40 and pixel[1] < 40 and pixel[2] < 40 for pixel in pixels)


def test_caption_keyword_colors_match_reference_roles():
    recipe = {
        "dish": "garlic butter pasta",
        "ingredients": [{"name": "pasta"}, {"name": "butter"}, {"name": "garlic"}],
        "vote": {"a": {"label": "grilled cheese"}, "b": {"label": "fried egg rice"}},
    }
    assert caption_word_color({"raw": "nine", "word": "nine"}, recipe) == KEYWORD_YELLOW
    assert caption_word_color({"raw": "garlic", "word": "garlic"}, recipe) == KEYWORD_GREEN
    assert caption_word_color({"raw": "A", "word": "a"}, recipe) == VOTE_A_COLOR
    assert caption_word_color({"raw": "B", "word": "b"}, recipe) == VOTE_B_COLOR
    assert caption_word_color({"raw": "a", "word": "a"}, recipe) == TEXT_COLOR
    assert caption_word_color({"raw": "the", "word": "the"}, recipe) == TEXT_COLOR


def test_lower_third_captions_sit_below_the_face():
    from pipeline.edit import _subtitle_position

    class Frame:
        h = 1920

    y = _subtitle_position(Frame(), 125, "lower_third", 320)[1]
    assert y > 1400
    assert y + 125 < 1920


def test_rendered_caption_keeps_keyword_color_beside_white_words():
    image, _ = render_highlighted_text(
        ["GARLIC", "BUTTER"],
        None,
        72,
        900,
        [KEYWORD_GREEN, TEXT_COLOR],
    )
    pixels = [pixel for pixel in image.getdata() if pixel[3] > 200]
    assert any(pixel[1] > 180 and pixel[0] < 120 for pixel in pixels)
    assert any(pixel[0] > 220 and pixel[1] > 220 and pixel[2] > 220 for pixel in pixels)
