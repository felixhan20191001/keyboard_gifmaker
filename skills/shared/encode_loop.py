"""Sample a complete local loop and publish only a verified keyboard GIF."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageSequence

# Keep the calling skill's path even when this script is a repository symlink.
SCRIPTS = Path(__file__).absolute().parent
SPECS = {"qk100": (135, 240, 128), "qk65": (172, 320, 128),
         "rt100pro": (240, 240, 55), "rt85": (320, 172, 51)}


def probe(src):
    data = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=nb_read_frames,duration:format=duration",
        "-of", "json", str(src)]))
    if not data["streams"]:
        raise ValueError("No video track")
    video = data["streams"][0]
    total = int(video.get("nb_read_frames", 0))
    duration = video.get("duration")
    if duration in (None, "N/A"):
        duration = data["format"].get("duration", 0)
    seconds = float(duration)
    if total < 2 or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Need at least two decoded frames and a valid duration")
    return total, seconds


def check_gif(path, n, cs):
    elapsed = 0
    changed = False
    dark = set()
    with Image.open(path) as gif:
        if gif.n_frames != n or gif.info.get("loop") != 0:
            raise ValueError("Wrong GIF frame count or loop mode")
        first = gif.convert("RGB")
        w, h = gif.size
        edges = {"top": (0, 0, w, 1), "bottom": (0, h-1, w, h),
                 "left": (0, 0, 1, h), "right": (w-1, 0, w, h)}
        for frame in ImageSequence.Iterator(gif):
            elapsed += frame.info.get("duration", 0)
            rgb = frame.convert("RGB")
            changed |= ImageChops.difference(first, rgb).getbbox() is not None
            for side, box in edges.items():
                if max(high for _, high in rgb.crop(box).getextrema()) <= 10:
                    dark.add(side)
    if elapsed != cs * 10 or not changed:
        raise ValueError("Incorrect GIF duration or no visible motion")
    if dark:
        print("Inspect possible black borders:", sorted(dark), file=sys.stderr)


def main():
    device, = [d for d in SPECS if (SCRIPTS / f"verify_{d}_gif.py").is_file()]
    width, height, cap = SPECS[device]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("gif", type=Path)
    if device == "rt85":
        parser.add_argument("--width", type=int, default=width)
        parser.add_argument("--height", type=int, default=height)
        parser.add_argument("--generated", action="store_true",
                            help="Fit short, locally generated loops to 10 fps")
    args = parser.parse_args()
    src, dst = args.source.absolute(), args.gif.absolute()
    if not src.is_file() or dst.suffix.lower() != ".gif" or os.path.lexists(dst):
        parser.error("Use an existing local video and a new .gif path")
    verify = [sys.executable, str(SCRIPTS / f"verify_{device}_gif.py"),
              "--max-frames", str(cap)]
    total, seconds = probe(src)
    n = min(total, cap, max(2, round(seconds * 10)))
    cs = n * 10
    if device == "rt85":
        width, height = args.width, args.height
        if min(width, height) <= 0:
            parser.error("Invalid screen size")
        verify += ["--width", str(width), "--height", str(height)]
        if not args.generated:
            n = min(total, cap)
        cs = min(n * 12, max(n * 10, round(seconds * 100)))
    indices = [round(i * (total - 1) / (n - 1)) for i in range(n)]
    select = "+".join(f"eq(n,{i})" for i in indices)
    last = cs - math.floor((n - 1) * cs / n + 0.5)
    graph = (f"[0:v:0]select='{select}',settb=1/100,setpts=round(N*{cs}/{n}),"
             f"scale={width}:{height}:flags=lanczos,setsar=1,split[a][b];"
             "[a]palettegen=max_colors=256:stats_mode=full[p];"
             "[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle[out]")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dst.parent) as folder:
        tmp = Path(folder) / dst.name
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n",
                        "-i", str(src), "-filter_complex", graph, "-map", "[out]",
                        "-fps_mode", "passthrough", "-enc_time_base", "1:100",
                        "-loop", "0", "-final_delay", str(last), str(tmp)], check=True)
        check_gif(tmp, n, cs)
        result = subprocess.run([*verify, str(tmp)], stdout=subprocess.PIPE, text=True)
        if result.returncode:
            print(result.stdout, file=sys.stderr)
            raise ValueError("Device verification failed")
        os.link(tmp, dst)  # Publish atomically without replacing an existing file.
    print(json.dumps(dict(device=device, source_frames=total, source_seconds=seconds,
                          gif_frames=n, gif_seconds=cs / 100, size=[width, height],
                          bytes=dst.stat().st_size, gif=str(dst)), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
