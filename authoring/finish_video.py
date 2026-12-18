"""Encode a cached Rive rehearsal. Run finish_video.py WORK [--out PATH]."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from captions import caption_lines, translated_track

FPS = 25
HERE = Path(__file__).resolve().parent


def executable():
    binary = shutil.which("ffmpeg")
    if binary:
        return binary
    from imageio_ffmpeg import get_ffmpeg_exe

    return get_ffmpeg_exe()


def timestamp(seconds):
    msec = round(seconds * 1000)
    return f"{msec//3600000:02}:{msec//60000%60:02}:{msec//1000%60:02},{msec%1000:03}"


def subtitle_track(work, timeline):
    with (work / "narration.srt").open("w", encoding="utf-8") as out:
        for i, (start, end, sentence) in enumerate(timeline["subtitles"], 1):
            print(
                f"{i}\n{timestamp(start)} --> {timestamp(end)}\n{caption_lines(sentence)}\n",
                file=out,
            )


def scene_track(work, timeline):
    # The image demuxer uses a 25 Hz clock. Quantize absolute sample times once.
    rows = timeline["captures"]
    final_frame = round(timeline["total"] * FPS)
    with (work / "scenes.txt").open("w") as out:
        for (start, name), (end, _) in zip(rows, rows[1:] + [[final_frame, None]]):
            assert end > start
            print(f"file '{name}'\nduration {(end-start)/FPS:.4f}", file=out)
        print(f"file '{rows[-1][1]}'", file=out)


def cursor_track(work, timeline):
    # Send exact cursor positions to ffmpeg's overlay filter. Each target comes
    # from the live bounding box of the control clicked in the browser.
    x0, y0 = timeline["motions"][0][1:]
    with (work / "cursor.txt").open("w") as out:

        def at(frame, x, y):
            print(
                f"{frame/FPS:.3f} overlay x {round(x)-24}, overlay y {round(y)-24};",
                file=out,
            )

        at(0, -60, -60)
        frames = round(0.44 * FPS)
        motions = timeline["motions"]
        for (start, x1, y1), (end, _, _) in zip(
            motions, motions[1:] + [[timeline["total"], 0, 0]]
        ):
            for i in range(1, frames + 1):
                u = i / frames
                blend = u * u * (3 - 2 * u)
                at(
                    round(start * FPS) + i,
                    x0 + (x1 - x0) * blend,
                    y0 + (y1 - y0) * blend,
                )
            if end - start > 1.6:
                at(round((start + 1.07) * FPS), -60, -60)
            x0, y0 = x1, y1


def encode(work, out):
    work = work.resolve()
    out = out.resolve()
    ffmpeg = executable()
    timeline = json.loads((work / "timeline.json").read_text(encoding="utf-8"))
    assert 180 <= timeline["total"] <= 300
    subtitle_track(work, timeline)
    translated_track(work / "narration.srt", work / "narration.fr.srt")
    scene_track(work, timeline)
    cursor_track(work, timeline)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp) / out.name
        subprocess.run(
            [
                ffmpeg,
                "-loglevel",
                "error",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                "scenes.txt",
                "-i",
                "pointer.png",
                "-i",
                "speech.wav",
                "-i",
                "narration.srt",
                "-i",
                "narration.fr.srt",
                "-filter_complex",
                f"[0:v]fps={FPS},sendcmd=f=cursor.txt[ui];[ui][1:v]overlay=eof_action=repeat[v]",
                "-map",
                "[v]",
                "-map",
                "2:a",
                "-map",
                "3:s",
                "-map",
                "4:s",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "16",
                "-preset",
                "fast",
                "-c:a",
                "aac",
                "-b:a",
                "112k",
                "-c:s",
                "mov_text",
                "-metadata",
                "title=Rive | Abidjan fleet collections",
                "-metadata:s:s:0",
                "language=eng",
                "-metadata:s:s:1",
                "language=fra",
                "-metadata:s:a:0",
                "language=eng",
                "-disposition:s:0",
                "0",
                "-disposition:s:1",
                "0",
                "-movflags",
                "+faststart",
                "-t",
                str(round(timeline["total"] * FPS) / FPS),
                dest,
            ],
            cwd=work,
            check=True,
        )
        subprocess.run(
            [ffmpeg, "-hide_banner", "-xerror", "-i", dest, "-f", "null", "-"],
            check=True,
        )
        dest.replace(out)
    shutil.copyfile(work / "narration.srt", out.with_suffix(".en.srt"))
    shutil.copyfile(work / "narration.fr.srt", out.with_suffix(".fr.srt"))
    if out.parent == HERE.parent:
        shutil.copyfile(work / "narration.srt", HERE / "narration.srt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--out", type=Path, default=HERE.parent / "Rive-demo.mp4")
    args = parser.parse_args()
    encode(args.work, args.out)
