import hashlib
import json
import re
import subprocess
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import ProviderUnavailable
from app.models import Script
from app.video.graphics import render_card
from app.video.subtitles import generate_srt


def storage_root() -> Path:
    root = Path(get_settings().media_storage_path).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_media(path: str) -> Path:
    root = storage_root()
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Media path escapes storage")
    return resolved


def run(command: list[str], cwd: Path | None = None) -> None:
    try:
        subprocess.run(command, cwd=cwd, check=True, capture_output=True, timeout=600)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ProviderUnavailable(
            "FFmpeg failed; verify binaries, audio and codecs"
        ) from None


def audio_duration(path: Path) -> float:
    try:
        result = subprocess.run(
            [
                get_settings().ffprobe_path,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        duration = float(json.loads(result.stdout)["format"]["duration"])
        if duration <= 0 or duration > 180:
            raise ValueError("Invalid audio length")
        return duration
    except FileNotFoundError:
        # Portable FFmpeg builds may omit ffprobe; probe the same input header.
        probe = subprocess.run(
            [get_settings().ffmpeg_path, "-i", str(path)],
            capture_output=True,
            timeout=30,
        )
        match = re.search(
            r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)",
            probe.stderr.decode(errors="replace"),
        )
        if not match:
            raise ProviderUnavailable("Cannot measure the generated audio") from None
        duration = int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3])
        if not 0 < duration <= 180:
            raise ProviderUnavailable("Invalid generated audio length") from None
        return duration
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        raise ProviderUnavailable("Cannot measure the generated audio") from None


def content_digest(path: Path, script: Script) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as media:
        for block in iter(lambda: media.read(1024 * 1024), b""):
            digest.update(block)
    digest.update(
        json.dumps(
            [script.full_script, script.title, script.caption, script.hashtags],
            ensure_ascii=False,
        ).encode()
    )
    return digest.hexdigest()


def render_video(
    script: Script,
    audio: Path,
    directory: Path,
    sources: str,
    assets: list[Path] | None = None,
    music: Path | None = None,
    archives: list[Path] | None = None,
) -> tuple[Path, Path, float]:
    directory.mkdir(parents=True, exist_ok=True)
    duration = audio_duration(audio)
    words = script.full_script.split()
    scene_count = max(1, min(8, len(script.scenes) or 5))
    weights = [float(scene.get("duration", 1)) for scene in script.scenes[:scene_count]]
    if not weights:
        weights = [3, 12, 20, 15, 10]
    total_weight = sum(weights)
    if total_weight <= 0 or any(weight <= 0 for weight in weights):
        raise ValueError("Scene durations must be positive")
    segments = []
    settings = get_settings()
    for index in range(scene_count):
        # Segment the actual narration so every spoken sentence is represented.
        start = round(sum(weights[:index]) / total_weight * len(words))
        end = round(sum(weights[: index + 1]) / total_weight * len(words))
        archive = archives[index % len(archives)] if archives else None
        screen_text = script.scenes[index].get("text") if script.scenes else None
        image = render_card(
            screen_text or " ".join(words[start:end]),
            script.title,
            sources,
            directory / f"scene_{index}.png",
            assets[index % len(assets)] if assets and not archive else None,
            transparent=bool(archive),
        )
        segment = directory / f"scene_{index}.mp4"
        if archive:
            visual_input = [
                "-stream_loop",
                "-1",
                "-i",
                str(archive),
                "-loop",
                "1",
                "-i",
                str(image),
            ]
            visual_filter = [
                "-filter_complex",
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,setsar=1[b];[b][1:v]overlay=0:0:shortest=1,"
                "fade=t=in:st=0:d=0.2[v]",
                "-map",
                "[v]",
            ]
        else:
            visual_input = ["-loop", "1", "-i", str(image)]
            visual_filter = ["-vf", "scale=1080:1920,setsar=1,fade=t=in:st=0:d=0.2"]
        run(
            [
                settings.ffmpeg_path,
                "-y",
                *visual_input,
                "-t",
                str(duration * weights[index] / total_weight),
                *visual_filter,
                "-r",
                "30",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(segment),
            ]
        )
        segments.append(f"file '{segment.name}'")
    (directory / "concat.txt").write_text("\n".join(segments), encoding="utf-8")
    (directory / "subtitles.srt").write_text(
        generate_srt(script.full_script, duration), encoding="utf-8"
    )
    output = directory / "final.mp4"
    music_input = ["-stream_loop", "-1", "-i", str(music)] if music else []
    music_mix = (
        [
            "-filter_complex",
            "[2:a]volume=0.08[m];[1:a][m]amix=inputs=2:duration=first[a]",
            "-map",
            "0:v",
            "-map",
            "[a]",
        ]
        if music
        else []
    )
    run(
        [
            settings.ffmpeg_path,
            "-y",
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            "concat.txt",
            "-i",
            str(audio),
            *music_input,
            *music_mix,
            "-vf",
            "subtitles=subtitles.srt:force_style='FontName=DejaVu Sans,"
            "FontSize=20,Alignment=2,MarginV=85,Outline=2'",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-r",
            "30",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-shortest",
            "final.mp4",
        ],
        cwd=directory,
    )
    thumbnail = render_card(
        script.title,
        script.title,
        sources,
        directory / "thumbnail.jpg",
        assets[0] if assets else None,
    )
    return output, thumbnail, duration
