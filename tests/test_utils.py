import pytest

from bot.utils import normalize_phone


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("+7 999 123-45-67", "+79991234567"),
        ("8 (999) 123-45-67", "+79991234567"),
        ("79991234567", "+79991234567"),
        ("123", None),
        ("not a phone", None),
    ],
)
def test_normalize_phone(source, expected):
    assert normalize_phone(source) == expected
