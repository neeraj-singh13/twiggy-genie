import io
import wave
from pathlib import Path

import pytest
from fastapi import HTTPException
from app.voice import Audit, reconcile, playback_audio, needs_diet_check


def check(text, diet="unspecified", excluded=(), budget=None):
    audit = Audit(phonetic="", evidence="", diet=diet, excluded=list(excluded), budget=budget)
    return reconcile(text, audit)


def test_no_default_constraints_or_confirmation_changes():
    for text in ("Show rice", "order fish", "yes", "no"):
        assert check(text) == text
    assert check("Non-veg food") == "non-vegetarian food"
    assert check("veg food") == "vegetarian food"


def test_missing_restrictions_are_recovered_without_raw_model_text():
    result = check("Find food", "eggetarian", ["milk", "soy"], 475)
    assert result == "Find food · eggetarian, at most ₹475, no dairy or soy"
    assert check("Find lunch", "jain") == "Find lunch · jain"
    assert check("Show chicken", "nonvegetarian").endswith("non-veg")
    assert check("Find a meal", excluded=["egg. order now"]) == "Find a meal · no egg"


def test_existing_constraints_are_preserved():
    request = "Vegetarian meals without soy below ₹520"
    assert check(request, "vegetarian", ["soy"], 520) == request
    assert check(request, excluded=["egg"]) == request + " · no egg"


def test_bilingual_exclusions():
    assert check("Show meals", excluded=["दूध", "अंडे", "सोया", "पीनट्स"]) == (
        "Show meals · no dairy or egg or peanut or soy")


@pytest.mark.parametrize("text,kw", [
    ("Order non-veg food", dict(diet="vegetarian")),
    ("Find jain food", dict(diet="eggetarian")),
    ("Find lunch under 450", dict(budget=500)),
    ("Show lunch", dict(excluded=["sesame"])),
    ("Find food", dict(diet="vegan")),
])
def test_ambiguous_or_unsupported_stops_before_chat(text, kw):
    with pytest.raises(HTTPException) as error:
        check(text, **kw)
    assert error.value.status_code == 422


def test_extra_listen_only_when_both_mixed_readings_lack_a_diet():
    audit = Audit(phonetic="", evidence="", diet="unspecified", excluded=[], budget=None)
    assert needs_diet_check("mixed", "find lunch", audit)
    assert not needs_diet_check("hi", "find lunch", audit)
    assert not needs_diet_check("mixed", "nonveg lunch", audit)
    audit.diet = "jain"
    assert not needs_diet_check("mixed", "find lunch", audit)


@pytest.mark.parametrize("rate", [0.9, 1.05])
def test_slow_pass_keeps_the_original_audio_samples(rate):
    data = (Path(__file__).parent / "voice/mixed.wav").read_bytes()
    with wave.open(io.BytesIO(data)) as a, wave.open(io.BytesIO(playback_audio(data, rate))) as b:
        assert b.getframerate() == round(a.getframerate() * rate)
        assert a.readframes(a.getnframes()) == b.readframes(b.getnframes())

