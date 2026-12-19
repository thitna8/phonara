"""Reading settings from a .env file."""
import os

from backend import config


def test_dotenv_values_are_loaded(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "environ", {})
    env = tmp_path / ".env"
    env.write_text(
        "# a comment\n"
        "LVAI_A=1\n"
        'LVAI_B = "two words"\n'
        "LVAI_C='single'\n"
        "LVAI_D=4 # trailing comment\n"
        "\n"
        "NOT A SETTING\n"
        "LVAI_E=a=b\n",
        encoding="utf-8",
    )
    config.load_dotenv(env)
    assert os.environ == {"LVAI_A": "1", "LVAI_B": "two words", "LVAI_C": "single",
                          "LVAI_D": "4", "LVAI_E": "a=b"}


def test_real_environment_variables_win(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "environ", {"LVAI_THREADS": "2"})
    env = tmp_path / ".env"
    env.write_text("LVAI_THREADS=16\nLVAI_MAX_CHARS=99\n", encoding="utf-8")
    config.load_dotenv(env)
    assert os.environ["LVAI_THREADS"] == "2"
    assert os.environ["LVAI_MAX_CHARS"] == "99"


def test_missing_file_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "environ", {})
    config.load_dotenv(tmp_path / "nope.env")
    assert os.environ == {}


def test_example_file_lists_every_setting_the_code_reads():
    text = (config.ROOT / ".env.example").read_text(encoding="utf-8")
    for name in ("LVAI_THREADS", "LVAI_F5_THREADS", "LVAI_MAX_CHARS", "LVAI_CLONE_MAX_CHARS"):
        assert f"{name}=" in text
