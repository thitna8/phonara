"""Cross-fading of generated chunks."""
import numpy as np

from backend.f5_engine import join_waves

SR = 1000


def test_single_chunk_is_returned_unchanged():
    wave = np.arange(10, dtype=np.float32)
    assert np.array_equal(join_waves([wave], SR), wave)


def test_each_join_overlaps_by_the_fade_length():
    chunks = [np.ones(500, dtype=np.float32) for _ in range(3)]
    fade = int(0.1 * SR)
    assert len(join_waves(chunks, SR, fade_seconds=0.1)) == 3 * 500 - 2 * fade


def test_crossfade_moves_smoothly_from_first_to_second_chunk():
    out = join_waves([np.ones(500, dtype=np.float32), np.zeros(500, dtype=np.float32)], SR, 0.1)
    fade = 100
    region = out[500 - fade:500]
    assert np.isclose(region[0], 1.0) and np.isclose(region[-1], 0.0)
    assert np.all(np.diff(region) <= 0)
    assert np.all(out[:500 - fade] == 1.0) and np.all(out[500:] == 0.0)


def test_chunks_shorter_than_the_fade_still_join():
    out = join_waves([np.ones(30, dtype=np.float32), np.ones(20, dtype=np.float32)], SR, 0.1)
    assert len(out) == 30 + 20 - 20  # fade shrinks to the shorter chunk
    assert np.allclose(out, 1.0)


def test_zero_fade_is_plain_concatenation():
    out = join_waves([np.ones(5, dtype=np.float32), np.zeros(5, dtype=np.float32)], SR, 0.0)
    assert len(out) == 10
