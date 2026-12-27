"""
clipper.py - core logic for generating clips from a YouTube link.

Pipeline:
  1. Download video (yt-dlp)
  2. Get transcript (youtube-transcript-api)
  3. Pick highlights: Claude (if ANTHROPIC_API_KEY set) -> heuristic fallback
     or use manual timestamps
  4. Cut clips with ffmpeg (optionally crop to vertical 9:16)

CLI examples:
  python clipper.py URL --auto 5
  python clipper.py URL --clips "0:30-1:15,2:00-2:45" --vertical
"""
import argparse
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import yt_dlp

CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5")


@dataclass
class Clip:
    start: float
    end: float
    title: str = ""
    reason: str = ""


# ---------------------------------------------------------------- helpers
def parse_ts(s: str) -> float:
    """'1:02:03' / '2:03' / '95' / '95.5' -> seconds."""
    total = 0.0
    for part in s.strip().split(":"):
        total = total * 60 + float(part)
    return total


def fmt_ts(sec: float) -> str:
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_manual(text: str) -> list[Clip]:
    """One clip per line or comma-separated: '0:30-1:15 optional title'."""
    clips = []
    for line in re.split(r"[\n,]+", text):
        if not line.strip():
            continue
        m = re.match(r"^\s*([\d:.]+)\s*(?:-|–|to)\s*([\d:.]+)\s*(.*)$", line)
        if not m:
            raise ValueError(f"Can't parse clip range: {line!r}")
        start, end = parse_ts(m.group(1)), parse_ts(m.group(2))
        if end <= start:
            raise ValueError(f"End must be after start: {line!r}")
        clips.append(Clip(start, end, m.group(3).strip()))
    return clips


def check_ffmpeg():
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found. Install it and make sure it's on your PATH.")


# --------------------------------------------------------------- download
def download_video(url: str, workdir: Path):
    """Returns (video_path, info_dict)."""
    workdir.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
        "outtmpl": str(workdir / "%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
    }
    # Cookies help get past YouTube's "confirm you're not a bot" check.
    # Put an exported cookies.txt in the same folder as this file.
    cookie_file = Path(__file__).parent / "cookies.txt"
    if cookie_file.exists():
        opts["cookiefile"] = str(cookie_file)
    elif os.environ.get("COOKIES_BROWSER"):
        opts["cookiesfrombrowser"] = (os.environ["COOKIES_BROWSER"].lower(),)

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
    return path, info


# ------------------------------------------------------------- transcript
def get_transcript(video_id: str) -> list[dict]:
    """Returns [{'text','start','duration'}, ...] or [] if unavailable."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return []
    try:
        try:  # v1.x API
            fetched = YouTubeTranscriptApi().fetch(video_id)
            return [{"text": s.text, "start": s.start, "duration": s.duration} for s in fetched]
        except AttributeError:  # older API
            return YouTubeTranscriptApi.get_transcript(video_id)
    except Exception as e:
        print(f"[warn] transcript unavailable: {e}")
        return []


# ------------------------------------------------------- highlight picking
HOOK_RE = re.compile(
    r"\b(secret|never|always|mistake|why|how|actually|crazy|insane|biggest|truth|"
    r"best|worst|important|problem|learn|changed|money|free|\d+)\b",
    re.I,
)


def heuristic_highlights(segs: list[dict], n: int, min_len: int, max_len: int) -> list[Clip]:
    """Score sliding windows by speech density + 'hook' words; greedy non-overlapping pick."""
    if not segs:
        return []
    total_end = segs[-1]["start"] + segs[-1]["duration"]
    target = (min_len + max_len) / 2
    candidates = []
    t = 0.0
    while t + min_len <= total_end:
        end = min(t + target, total_end)
        window = [s for s in segs if t <= s["start"] < end]
        if window:
            text = " ".join(s["text"] for s in window)
            words = len(text.split())
            score = words / (end - t) + 0.4 * len(HOOK_RE.findall(text))
            start = window[0]["start"]
            real_end = window[-1]["start"] + window[-1]["duration"]
            candidates.append((score, Clip(start, real_end, text[:60] + "...", "High speech density / hook words")))
        t += 10
    candidates.sort(key=lambda c: c[0], reverse=True)

    picked: list[Clip] = []
    for _, clip in candidates:
        if all(clip.end <= p.start or clip.start >= p.end for p in picked):
            picked.append(clip)
        if len(picked) == n:
            break
    return sorted(picked, key=lambda c: c.start)


def claude_highlights(segs: list[dict], n: int, min_len: int, max_len: int, title: str = "") -> list[Clip]:
    """Ask Claude to choose the most clip-worthy moments."""
    import anthropic

    lines = [f"[{fmt_ts(s['start'])}] {s['text'].replace(chr(10), ' ')}" for s in segs]
    transcript = "\n".join(lines)[:400_000]
    prompt = f"""You are a short-form video editor. From this timestamped transcript of the video "{title}", pick the {n} best moments to turn into standalone clips.

Rules:
- Each clip must be between {min_len} and {max_len} seconds long.
- Start on a strong hook, end on a natural stopping point (complete thought).
- Clips must not overlap.
- Prefer moments that are surprising, emotional, funny, insightful, or self-contained.

Return ONLY a JSON array, no prose, no code fences:
[{{"start": <seconds>, "end": <seconds>, "title": "<catchy title>", "reason": "<why it works>"}}]

Transcript:
{transcript}"""
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=CLAUDE_MODEL, max_tokens=2000, messages=[{"role": "user", "content": prompt}]
    )
    text = "".join(b.text for b in msg.content if b.type == "text")
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    clips = []
    for item in json.loads(text):
        start, end = float(item["start"]), float(item["end"])
        if end > start:
            clips.append(Clip(start, end, item.get("title", ""), item.get("reason", "")))
    return sorted(clips, key=lambda c: c.start)[:n]


def find_highlights(segs, n, min_len, max_len, title=""):
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            clips = claude_highlights(segs, n, min_len, max_len, title)
            if clips:
                return clips
        except Exception as e:
            print(f"[warn] Claude highlight detection failed, using heuristic: {e}")
    return heuristic_highlights(segs, n, min_len, max_len)


# ---------------------------------------------------------------- cutting
def cut_clip(video: Path, clip: Clip, out_path: Path, vertical: bool = False) -> Path:
    """Frame-accurate cut (re-encodes). vertical=True center-crops to 9:16."""
    check_ffmpeg()
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", str(clip.start), "-i", str(video), "-t", str(clip.end - clip.start),
    ]
    if vertical:
        cmd += ["-vf", "crop=ih*9/16:ih,scale=1080:1920"]
    cmd += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_path),
    ]
    subprocess.run(cmd, check=True)
    return out_path


def safe_name(s: str) -> str:
    return re.sub(r"[^\w\- ]", "", s).strip().replace(" ", "_")[:40]


# ------------------------------------------------------------ orchestrator
def make_clips(url, out_dir, clips=None, auto_n=5, min_len=20, max_len=60, vertical=False, progress=print):
    """Returns list of (Clip, Path). Pass `clips` for manual mode, else auto-detects."""
    check_ffmpeg()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    progress("Downloading video...")
    video, info = download_video(url, out_dir / "_source")
    duration = info.get("duration") or 0

    if clips is None:
        progress("Fetching transcript...")
        segs = get_transcript(info["id"])
        if not segs:
            raise RuntimeError("No transcript available for auto mode. Use manual timestamps instead.")
        progress("Finding highlights...")
        clips = find_highlights(segs, auto_n, min_len, max_len, info.get("title", ""))

    results = []
    for i, clip in enumerate(clips, 1):
        if duration:
            clip.end = min(clip.end, duration)
        name = f"clip_{i:02d}_{safe_name(clip.title)}.mp4" if clip.title else f"clip_{i:02d}.mp4"
        progress(f"Cutting clip {i}/{len(clips)} ({fmt_ts(clip.start)}-{fmt_ts(clip.end)})...")
        results.append((clip, cut_clip(video, clip, out_dir / name, vertical)))
    return results


def main():
    ap = argparse.ArgumentParser(description="Generate clips from a YouTube video")
    ap.add_argument("url")
    ap.add_argument("--clips", help='Manual ranges, e.g. "0:30-1:15,2:00-2:45"')
    ap.add_argument("--auto", type=int, default=5, help="Number of auto clips")
    ap.add_argument("--min-len", type=int, default=20)
    ap.add_argument("--max-len", type=int, default=60)
    ap.add_argument("--vertical", action="store_true", help="Crop to 9:16")
    ap.add_argument("--out", default="clips")
    args = ap.parse_args()

    manual = parse_manual(args.clips) if args.clips else None
    for clip, path in make_clips(args.url, args.out, manual, args.auto, args.min_len, args.max_len, args.vertical):
        print(f"{path}  [{fmt_ts(clip.start)}-{fmt_ts(clip.end)}]  {clip.title}")


if __name__ == "__main__":
    main()
