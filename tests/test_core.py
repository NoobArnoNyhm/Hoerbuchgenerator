import pytest

from hoerbuchgenerator.naming import make_slug
from hoerbuchgenerator.text import chunk_text, split_sentences


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Jürgen Müller", "juergen_mueller"),
        ("Änne Öztürk", "aenne_oeztuerk"),
        ("Straße / Nord", "strasse_nord"),
        ("  Mehr  als... ein Name  ", "mehr_als..._ein_name"),
    ],
)
def test_make_slug_transliterates_and_sanitizes_names(name, expected):
    assert make_slug(name) == expected


@pytest.mark.parametrize("name", ["", "...", "CON", "lpt1.txt"])
def test_make_slug_rejects_empty_and_reserved_names(name):
    with pytest.raises(ValueError):
        make_slug(name)


def test_chunk_text_uses_last_sentence_end_in_range():
    sentences = ["A" * 349 + ".", "B" * 128 + ".", "C" * 88 + ".", "D" * 149 + "."]
    chunks = chunk_text(" ".join(sentences), min_chars=400, max_chars=600)
    assert chunks == [" ".join(sentences[:3]), sentences[3]]
    assert len(chunks[0]) == 570


def test_chunk_text_uses_first_sentence_after_maximum():
    sentences = ["A" * 349 + ".", "B" * 368 + ".", "Weiter."]
    chunks = chunk_text(" ".join(sentences), min_chars=400, max_chars=600)
    assert chunks == [" ".join(sentences[:2]), sentences[2]]
    assert len(chunks[0]) == 720


@pytest.mark.parametrize(("minimum", "maximum", "expected"), [
    (400, 600, 400),
    (399, 600, 600),
])
def test_chunk_text_accepts_inclusive_boundaries(minimum, maximum, expected):
    sentences = ["A" * 399 + ".", "B" * 198 + ".", "C" * 100 + "."]
    if expected == 400:
        sentences[1] = "B" * 199 + "."
    chunks = chunk_text(" ".join(sentences), min_chars=minimum, max_chars=maximum)
    assert len(chunks[0]) == expected


@pytest.mark.parametrize("text", [
    "Prof. Weber kam am 12. Mai.",
    "Dr. Müller erklärte z. B. den Ablauf.",
    "Das gilt z.B. für Anna und Max.",
    "Das heißt d. h. etwas anderes.",
    "Am 3. Okt. 2026 ging es los.",
    "Am 12. 05. 2025 begann die Reise.",
    "Am 12.05. 2025 begann die Reise.",
    "Sie nutzt u. a. ein Beispiel.",
    "Er kommt i. d. R. am Abend.",
])
def test_sentence_splitter_keeps_abbreviations_and_dates_together(text):
    assert split_sentences(f"{text} Danach geht es weiter.") == [
        text, "Danach geht es weiter.",
    ]


@pytest.mark.parametrize("text", [
    "Das war 2025. Danach ging es weiter.",
    "Das Kapitel endet hier. Jetzt beginnt das nächste.",
    "Wie spät ist es? Bald ist es Zeit!",
])
def test_sentence_splitter_still_splits_real_sentence_endings(text):
    assert len(split_sentences(text)) == 2


def test_chunk_text_uses_same_sentence_boundaries():
    assert chunk_text(
        "Prof. Weber kam am 12. Mai. Danach ging er.", min_chars=10, max_chars=28,
    ) == ["Prof. Weber kam am 12. Mai.", "Danach ging er."]


def test_chunk_text_rejects_empty_input_and_preserves_short_paragraphs():
    with pytest.raises(ValueError):
        chunk_text(" \n ", 10, 20)

    assert chunk_text("Hi.\n\nEin neuer Absatz.", 10, 20) == ["Hi.", "Ein neuer Absatz."]


def test_chunk_text_does_not_split_long_sentence_or_word():
    text = "Ein " + "a" * 700 + " Wort. Ende."
    assert chunk_text(text, 400, 600) == [text[:-6], "Ende."]


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_chunk_text_joins_wrapped_lines_with_whitespace(line_break):
    chunks = chunk_text(f"Ein Satz wird{line_break}hier umgebrochen.", 10, 100)

    assert chunks == ["Ein Satz wird hier umgebrochen."]
    assert all("\r" not in chunk and "\n" not in chunk for chunk in chunks)


def test_chunk_text_wrapped_long_text_preserves_text():
    text = "Ein langer Beispielsatz wird an mehreren Stellen umgebrochen."
    wrapped = (
        "Ein langer Beispielsatz wird\n"
        "an mehreren Stellen\n"
        "umgebrochen."
    )

    chunks = chunk_text(wrapped, min_chars=10, max_chars=20)

    assert chunks == chunk_text(text, min_chars=10, max_chars=20)
    assert " ".join(chunks) == text


def test_sentence_splitter_handles_quotes_initials_and_decimal_numbers():
    text = 'Prof. A. Müller sagte: "Das sind 3,14 Euro!" Danach ging er.'
    assert split_sentences(text) == [
        'Prof. A. Müller sagte: "Das sind 3,14 Euro!"',
        "Danach ging er.",
    ]


def test_sentence_splitter_handles_multilingual_punctuation():
    assert split_sentences("你好。再见！") == ["你好。", "再见！"]


@pytest.mark.parametrize(("text", "expected"), [
    ('Sie sagte: „Los!“ Danach ging sie.', ['Sie sagte: „Los!“', 'Danach ging sie.']),
    ('Er rief (laut!). Danach ging er.', ['Er rief (laut!).', 'Danach ging er.']),
    ('彼は「はい。」と言った。次へ。', ['彼は「はい。」', 'と言った。', '次へ。']),
    ('Dr. Smith saw A. Brown. Then he left.', ['Dr. Smith saw A. Brown.', 'Then he left.']),
])
def test_sentence_splitter_keeps_closing_punctuation(text, expected):
    assert split_sentences(text) == expected


def test_chunk_text_keeps_unpunctuated_remainder_after_a_sentence():
    text = "Ein erster Satz. Danach folgt Text ohne Satzzeichen"
    chunks = chunk_text(text, 10, 20)
    assert chunks == ["Ein erster Satz.", "Danach folgt Text ohne Satzzeichen"]
    assert " ".join(chunks) == text
