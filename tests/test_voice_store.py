"""Saved voices on disk: voices/<id>/ref.wav + meta.json."""
import json

import pytest
from pydub import AudioSegment

from backend import voice_store


def segment(seconds=3.0):
    return AudioSegment.silent(duration=int(seconds * 1000), frame_rate=24000).set_channels(1)


@pytest.mark.parametrize("bad", ["", "../etc", "a/b", "A", "has space", "x" * 61, "..", None])
def test_valid_id_rejects_unsafe_values(bad):
    assert voice_store.valid_id(bad) is False


@pytest.mark.parametrize("good", ["a", "my-voice-1a2b3c", "123"])
def test_valid_id_accepts_slugs(good):
    assert voice_store.valid_id(good) is True


def test_create_voice_writes_audio_and_metadata(isolated_dirs):
    meta = voice_store.create_voice("Hello World!", "  some words  ", segment(3))
    assert meta["id"].startswith("hello-world-")
    assert meta["name"] == "Hello World!"
    assert meta["ref_text"] == "some words"
    assert meta["duration"] == 3.0
    folder = isolated_dirs.voices / meta["id"]
    assert (folder / "ref.wav").is_file()
    assert json.loads((folder / "meta.json").read_text(encoding="utf-8")) == meta
    assert voice_store.ref_path(meta["id"]) == folder / "ref.wav"


def test_create_voice_falls_back_to_a_generic_slug(isolated_dirs):
    meta = voice_store.create_voice("!!!", "text here", segment())
    assert meta["id"].startswith("voice-")


def test_same_name_gets_distinct_ids(isolated_dirs):
    a = voice_store.create_voice("Anna", "text one", segment())
    b = voice_store.create_voice("Anna", "text two", segment())
    assert a["id"] != b["id"]


def test_get_voice_round_trip_and_missing(isolated_dirs):
    meta = voice_store.create_voice("Anna", "text here", segment())
    assert voice_store.get_voice(meta["id"]) == meta
    assert voice_store.get_voice("missing-000000") is None
    assert voice_store.get_voice("../escape") is None


def test_get_voice_ignores_folders_without_audio(isolated_dirs):
    meta = voice_store.create_voice("Anna", "text here", segment())
    voice_store.ref_path(meta["id"]).unlink()
    assert voice_store.get_voice(meta["id"]) is None


def test_list_voices_is_newest_first(isolated_dirs, monkeypatch):
    stamps = iter(["2026-01-01T10:00:00", "2026-01-01T11:00:00", "2026-01-01T12:00:00"])
    monkeypatch.setattr(voice_store.time, "strftime", lambda fmt: next(stamps))
    first = voice_store.create_voice("One", "text one", segment())
    second = voice_store.create_voice("Two", "text two", segment())
    third = voice_store.create_voice("Three", "text three", segment())
    assert [v["id"] for v in voice_store.list_voices()] == [third["id"], second["id"], first["id"]]


def test_list_voices_skips_stray_files_and_folders(isolated_dirs):
    (isolated_dirs.voices / "notes.txt").write_text("not a voice")
    (isolated_dirs.voices / "empty-folder").mkdir()
    assert voice_store.list_voices() == []


def test_delete_voice_removes_the_folder(isolated_dirs):
    meta = voice_store.create_voice("Anna", "text here", segment())
    assert voice_store.delete_voice(meta["id"]) is True
    assert not (isolated_dirs.voices / meta["id"]).exists()
    assert voice_store.delete_voice(meta["id"]) is False
    assert voice_store.delete_voice("../escape") is False
