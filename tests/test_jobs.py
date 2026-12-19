"""Background clone jobs, tested by running them directly (no worker thread needed)."""
import time

import numpy as np
import soundfile as sf
from pydub import AudioSegment

from backend import config, voice_store
from backend.jobs import Job, JobManager
from tests.conftest import FakeF5, SR


def make_voice():
    seg = AudioSegment.silent(duration=3000, frame_rate=24000).set_channels(1)
    return voice_store.create_voice("Tester", "reference words", seg)


def new_job(manager, voice_id, text="Hello world"):
    return manager.submit(voice_id, text, 8, 0.0, 1.0, None)


def test_run_writes_audio_and_marks_job_done(isolated_dirs):
    voice = make_voice()
    f5 = FakeF5()
    manager = JobManager(f5)
    job = new_job(manager, voice["id"])
    manager._run(job)

    assert job.status == "done" and job.error is None
    assert job.chunks_done == 2 and job.chunks_total == 2
    assert job.audio_seconds == 1.0
    assert job.finished is not None
    audio, sr = sf.read(isolated_dirs.outputs / job.filename)
    assert sr == SR and len(audio) == SR
    assert job.filename.startswith("clone_") and voice["id"] in job.filename
    call = f5.calls[0]
    assert call["ref_text"] == "reference words" and call["text"] == "Hello world"
    assert call["ref_wav"] == voice_store.ref_path(voice["id"])


def test_run_reports_engine_errors_instead_of_crashing(isolated_dirs):
    voice = make_voice()
    manager = JobManager(FakeF5())
    job = new_job(manager, voice["id"], text="BOOM")
    manager._run(job)
    assert job.status == "error"
    assert job.error == "RuntimeError: boom"
    assert job.filename is None and job.finished is not None


def test_run_fails_cleanly_when_the_voice_was_deleted(isolated_dirs):
    voice = make_voice()
    manager = JobManager(FakeF5())
    job = new_job(manager, voice["id"])
    voice_store.delete_voice(voice["id"])
    manager._run(job)
    assert job.status == "error"
    assert "voice was deleted" in job.error


def test_worker_thread_processes_queued_jobs(isolated_dirs):
    voice = make_voice()
    manager = JobManager(FakeF5())
    manager.start()
    try:
        job = new_job(manager, voice["id"])
        deadline = time.time() + 5
        while job.status not in ("done", "error") and time.time() < deadline:
            time.sleep(0.02)
        assert job.status == "done"
    finally:
        manager.stop()


def test_queue_positions_follow_submission_order(isolated_dirs):
    manager = JobManager(FakeF5())  # worker not started: jobs stay queued
    jobs = [new_job(manager, "v", f"text {i}") for i in range(3)]
    assert [manager.queue_position(j) for j in jobs] == [1, 2, 3]
    jobs[0].status = "running"
    assert manager.queue_position(jobs[0]) is None
    assert [manager.queue_position(j) for j in jobs[1:]] == [1, 2]


def test_list_is_newest_first_and_get_finds_jobs(isolated_dirs):
    manager = JobManager(FakeF5())
    a, b = new_job(manager, "v"), new_job(manager, "v")
    a.created, b.created = 100.0, 200.0
    assert [j.id for j in manager.list()] == [b.id, a.id]
    assert manager.get(a.id) is a
    assert manager.get("nope") is None


def test_old_finished_jobs_are_pruned_but_active_ones_stay(isolated_dirs):
    manager = JobManager(FakeF5())
    for i in range(JobManager.MAX_KEPT + 5):
        old = Job(f"old{i}", "v", "t", 8, 0.0, 1.0, None, status="done", created=float(i))
        manager._jobs[old.id] = old
    fresh = new_job(manager, "v")
    assert len(manager._jobs) == JobManager.MAX_KEPT
    assert fresh.id in manager._jobs
    assert "old0" not in manager._jobs and f"old{JobManager.MAX_KEPT + 4}" in manager._jobs


def test_to_dict_hides_the_text_and_reports_its_length():
    job = Job("abc", "v", "secret words", 8, 0.0, 1.0, None)
    d = job.to_dict()
    assert "text" not in d and d["text_chars"] == len("secret words")
    assert d["elapsed_seconds"] == 0.0 and d["status"] == "queued"
    job.started, job.finished = 100.0, 112.34
    assert job.to_dict()["elapsed_seconds"] == 12.3


def test_output_folder_comes_from_config(isolated_dirs):
    assert config.OUTPUT_DIR == isolated_dirs.outputs
    assert np.isclose(SR, 24000)
