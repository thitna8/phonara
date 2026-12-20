import pytest

from backend import delivery as dv
from backend.script_markup import ScriptError, Section, Selection, parse_script

FILM = (
    "[deep-mysterious+suspenseful]What if the ending was never a twist at all?[/]\n\n"
    "[documentary+calm-reflective]The film plants its clues in plain sight.[/] "
    "[low-ominous+slow-deliberate intensity=80]Then the lights go out.[/]\n\n"
    "[calm-reflective+soft-intimate+slow-deliberate pace=90]And we are left alone with what we saw.[/]"
)


def test_plain_text_is_one_untagged_section_with_the_default():
    default = Selection(("documentary",), 0.6)
    (s,) = parse_script("Just some words.", default)
    assert s.text == "Just some words." and s.selection == default and not s.tagged


def test_no_default_means_neutral():
    (s,) = parse_script("Hello.")
    assert s.delivery().is_neutral()


def test_a_tag_sets_styles_intensity_and_pace():
    (s,) = parse_script("[low-ominous+slow-deliberate intensity=70 pace=90]Dark.[/]")
    assert s.selection == Selection(("low-ominous", "slow-deliberate"), 0.7, 0.9)
    assert s.tagged and s.text == "Dark."
    assert s.delivery() == dv.combine(["low-ominous", "slow-deliberate"], 0.7, 0.9)


def test_film_example_gives_each_section_its_own_style():
    sections = parse_script(FILM)
    assert [s.selection.styles for s in sections] == [
        ("deep-mysterious", "suspenseful"),
        ("documentary", "calm-reflective"),
        ("low-ominous", "slow-deliberate"),
        ("calm-reflective", "soft-intimate", "slow-deliberate"),
    ]
    assert sections[2].selection.intensity == 0.8
    assert sections[3].selection.pace == 0.9
    assert all(s.tagged for s in sections)


def test_offsets_point_back_into_the_script():
    for s in parse_script(FILM):
        assert FILM[s.start:s.end] == s.text


def test_untagged_text_between_tags_uses_the_default():
    default = Selection(("conversational",))
    sections = parse_script("Intro. [dramatic]Big moment.[/] Outro.", default)
    assert [(s.text.strip(), s.selection.styles, s.tagged) for s in sections] == [
        ("Intro.", ("conversational",), False),
        ("Big moment.", ("dramatic",), True),
        ("Outro.", ("conversational",), False),
    ]


def test_a_tag_replaces_the_default_instead_of_adding_to_it():
    (s,) = parse_script("[sad]Gone.[/]", Selection(("excited",)))
    assert s.selection.styles == ("sad",)


def test_whitespace_only_sections_are_skipped():
    sections = parse_script("  \n[sad]Hi.[/]\n  ")
    assert len(sections) == 1 and sections[0].text == "Hi."


def test_brackets_that_are_not_tags_stay_as_text():
    (s,) = parse_script("See note [1] and [Note] too.")
    assert s.text == "See note [1] and [Note] too."


def test_escaped_bracket_is_literal():
    (s,) = parse_script(r"Write \[sad] to mark sadness.")
    assert s.text == "Write [sad] to mark sadness."


def test_engine_restriction_is_applied_to_the_section():
    (s,) = parse_script("[low-ominous]Dark.[/]")
    assert s.delivery("kokoro") == s.delivery()
    with pytest.raises(KeyError):
        s.delivery("nope")


@pytest.mark.parametrize("script, message", [
    ("[sad]one [dramatic]two[/][/]", "already open"),
    ("no tag [/]", "no style open"),
    ("[sad]never closed", "never closed"),
    ("[nonsense]x[/]", "Unknown style 'nonsense'"),
    ("[whispering+excited]x[/]", "cannot be combined"),
    ("[sad intensity=101]x[/]", "between 0 and 100"),
    ("[sad pace=10]x[/]", "between 50 and 150"),
])
def test_bad_scripts_give_clear_errors(script, message):
    with pytest.raises(ScriptError, match=message):
        parse_script(script)


def test_errors_say_which_line():
    with pytest.raises(ScriptError, match=r"line 3") as info:
        parse_script("fine\n\n[nonsense]x[/]")
    assert info.value.line == 3


def test_section_is_a_plain_value_object():
    assert Section("a", Selection(), 0, 1, False) == Section("a", Selection(), 0, 1, False)


def test_offsets_are_right_for_plain_text_between_tags():
    script = "Intro words. [dramatic]Big moment.[/] Outro words."
    sections = parse_script(script)
    assert [script[s.start:s.end] for s in sections] == ["Intro words. ", "Big moment.", " Outro words."]
    assert [s.text for s in sections] == ["Intro words. ", "Big moment.", " Outro words."]


def test_clashing_default_styles_are_reported_without_a_line_number():
    with pytest.raises(ScriptError, match="cannot be combined") as info:
        parse_script("Hi.", Selection(("whispering", "excited")))
    assert "line" not in str(info.value)


def test_unknown_default_style_is_reported():
    with pytest.raises(ScriptError, match="Unknown style 'nope'"):
        parse_script("Hi.", Selection(("nope",)))
