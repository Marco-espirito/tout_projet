import os
import subprocess

import pytest

from app.core.config import get_settings
from app.models import Script
from app.video.render import render_video


@pytest.mark.ffmpeg
@pytest.mark.parametrize("archives_and_music", [False, True])
def test_real_vertical_render_with_test_audio(
    tmp_path, monkeypatch, archives_and_music
):
    binary = os.environ.get("TEST_FFMPEG_PATH")
    if not binary:
        pytest.skip("Configure TEST_FFMPEG_PATH to run real FFmpeg rendering")
    monkeypatch.setenv("FFMPEG_PATH", binary)
    get_settings.cache_clear()
    audio = tmp_path / "fixture.wav"
    # Explicit synthetic tone for testing; this is not a voice-off implementation.
    subprocess.run(
        [
            binary,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:a",
            "pcm_s16le",
            str(audio),
        ],
        check=True,
        capture_output=True,
    )
    script = Script(
        full_script="Ceci est un test de montage.",
        title="Test technique",
        caption="Test",
        hashtags=[],
        scenes=[{"scene": 1, "duration": 2}],
        duration_target=30,
        language="fr",
    )
    archive = tmp_path / "archive.mp4"
    if archives_and_music:
        subprocess.run(
            [
                binary,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=320x240:rate=30:duration=2",
                "-c:v",
                "libx264",
                str(archive),
            ],
            check=True,
            capture_output=True,
        )
    output, thumbnail, duration = render_video(
        script,
        audio,
        tmp_path / "render",
        "TEST FIXTURE",
        music=audio if archives_and_music else None,
        archives=[archive] if archives_and_music else None,
    )
    assert output.stat().st_size > 1000 and thumbnail.is_file()
    assert 1.9 <= duration <= 2.1
    result = subprocess.run(
        [binary, "-i", str(output), "-f", "null", "-"], capture_output=True, check=True
    )
    details = result.stderr.decode(errors="replace")
    assert "1080x1920" in details and "h264" in details and "aac" in details
    assert "30 fps" in details
    get_settings.cache_clear()
