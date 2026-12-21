def timestamp(seconds: float) -> str:
    milliseconds = round(seconds * 1000)
    hours, rest = divmod(milliseconds, 3600000)
    minutes, rest = divmod(rest, 60000)
    seconds, milliseconds = divmod(rest, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def generate_srt(text: str, duration: float, words_per_cue: int = 4) -> str:
    """Estimated timing from spoken word proportions; not forced alignment."""
    words = text.split()
    if not words or duration <= 0 or not 2 <= words_per_cue <= 6:
        raise ValueError("Invalid subtitle parameters")
    cues: list[str] = []
    for start in range(0, len(words), words_per_cue):
        end = min(start + words_per_cue, len(words))
        interval = timestamp(start / len(words) * duration) + " --> "
        interval += timestamp(end / len(words) * duration)
        cues.append(f"{len(cues)+1}\n{interval}\n{' '.join(words[start:end])}\n")
    return "\n".join(cues)
