"""Align French captions to the recorded English narration.

Run python3 authoring/captions.py to refresh the sidecar from existing timings.
The full movie build also embeds both subtitle tracks.
"""

from pathlib import Path

HERE = Path(__file__).resolve().parent


def caption_lines(text):
    """Balance two lines without splitting an amount or its unit."""
    if len(text) <= 42:
        return text
    options = [
        (text[:i], text[i + 1 :])
        for i, char in enumerate(text)
        if char == " "
        and not (text[i - 1].isdigit() and text[i + 1].isdigit())
        and not text[i + 1 :].startswith(("FCFA", "?", "»"))
    ]
    left, right = min(options, key=lambda pair: max(map(len, pair)))
    return left + "\n" + right


def translated_track(source, target):
    blocks = source.read_text(encoding="utf-8").strip().split("\n\n")
    text = (HERE / "subtitles-fr.txt").read_text(encoding="utf-8").splitlines()
    if len(blocks) != len(text) or not all(text):
        raise ValueError("Supply one French caption per spoken sentence.")
    target.write_text(
        "".join(
            "\n".join(block.splitlines()[:2]) + "\n" + caption_lines(line) + "\n\n"
            for block, line in zip(blocks, text)
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    translated_track(HERE.parent / "Rive-demo.en.srt", HERE.parent / "Rive-demo.fr.srt")
