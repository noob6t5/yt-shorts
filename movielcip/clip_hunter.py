import argparse
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
import pysubs2


DEFAULT_KEYWORDS = [
    "लाश", "खून", "जेल", "पुलिस", "भाग", "मार", "हत्या", "सस्पेंस",
    "धोखा", "कैदी", "हथियार", "अस्पताल", "बम", "गायब", "डर", "रहस्य",
    "खतरा", "सबूत", "कातिल", "साजिश",
]

DEFAULT_WM_TEXT = "@techclips-z2x"

WM_POSITIONS = {
    "top-left": ("20", "20"),
    "top-right": ("W-w-20", "20"),
    "bottom-left": ("20", "H-h-20"),
    "bottom-right": ("W-w-20", "H-h-20"),
    "center": ("(W-w)/2", "(H-h)/2"),
}


@dataclass
class Window:
    start_s: float
    end_s: float
    source: str
    label: str


def parse_time_to_sec(val: str) -> float:
    parts = val.strip().split(":")
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    raise ValueError(f"Invalid timestamp format: {val}")


def fmt_sec(sec: float) -> str:
    total = max(0.0, sec)
    h = int(total // 3600)
    m = int((total % 3600) // 60)
    s = total % 60.0
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def clean_sub_text(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw)
    txt = txt.replace("\\N", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", txt).strip()


def build_text_watermark_png(text: str, out_png: Path, font_size: int = 36) -> Path:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise RuntimeError("Install Pillow (`pip install pillow`) to use --wm-text.") from exc

    font = None
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/system/fonts/Roboto-Bold.ttf",
    ):
        if Path(candidate).exists():
            font = ImageFont.truetype(candidate, font_size)
            break
    if font is None:
        font = ImageFont.load_default()

    dummy = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), text, font=font)
    pad_x, pad_y = 18, 10
    w = max(1, (bbox[2] - bbox[0]) + pad_x * 2)
    h = max(1, (bbox[3] - bbox[1]) + pad_y * 2)

    img = Image.new("RGBA", (w, h), (0, 0, 0, 130))
    draw = ImageDraw.Draw(img)
    draw.text((pad_x - bbox[0], pad_y - bbox[1]), text, font=font, fill=(255, 255, 255, 235))
    img.save(out_png)
    return out_png


def ytdlp_base_cmd(
    ytdlp_bin: str,
    cookies: str | None = None,
    extractor_args: str | None = None,
) -> list[str]:
    cmd = [ytdlp_bin, "--no-playlist"]
    if cookies:
        cmd.extend(["--cookies", cookies])
    if extractor_args:
        cmd.extend(["--extractor-args", extractor_args])
    return cmd


def fetch_subtitles(
    url: str,
    lang: str,
    out_dir: Path,
    ytdlp_bin: str = "yt-dlp",
    cookies: str | None = None,
    extractor_args: str | None = None,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    tmpl = str(out_dir / "%(id)s.%(ext)s")
    cmd = [
        *ytdlp_base_cmd(ytdlp_bin, cookies, extractor_args),
        "--skip-download",
        "--write-auto-subs",
        "--write-subs",
        "--sub-lang", lang,
        "--sub-format", "vtt/srt/best",
        "--convert-subs", "srt",
        "-o", tmpl,
        url,
    ]
    subprocess.run(cmd, check=True)

    candidates = sorted(
        list(out_dir.glob("*.srt")) + list(out_dir.glob("*.vtt")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError(f"No '{lang}' subtitles found for {url}.")
    return candidates[0]


def get_stream_urls(
    url: str,
    max_res: int = 1080,
    ytdlp_bin: str = "yt-dlp",
    cookies: str | None = None,
    extractor_args: str | None = None,
) -> tuple[str, str]:
    base = ytdlp_base_cmd(ytdlp_bin, cookies, extractor_args)
    v_cmd = [
        *base,
        "-g",
        "-f", f"bv*[height<={max_res}][ext=mp4]/bv*[height<={max_res}]/b",
        url,
    ]
    a_cmd = [
        *base,
        "-g",
        "-f", "ba[ext=m4a]/ba/b",
        url,
    ]
    v_out = subprocess.run(v_cmd, capture_output=True, text=True, check=True)
    a_out = subprocess.run(a_cmd, capture_output=True, text=True, check=True)

    v_lines = [ln.strip() for ln in v_out.stdout.splitlines() if ln.strip().startswith("http")]
    a_lines = [ln.strip() for ln in a_out.stdout.splitlines() if ln.strip().startswith("http")]

    if not v_lines:
        raise RuntimeError("No valid video stream URL returned by yt-dlp.")
    if not a_lines:
        raise RuntimeError("No valid audio stream URL returned by yt-dlp.")

    return v_lines[-1], a_lines[-1]


def find_keyword_windows(
    sub_path: Path,
    keywords: list[str],
    pre_sec: float,
    post_sec: float,
    min_gap_sec: float,
    max_clips: int,
) -> list[Window]:
    subs = pysubs2.load(str(sub_path), encoding="utf-8")
    pattern = re.compile("|".join(re.escape(k) for k in keywords), re.IGNORECASE)
    windows: list[Window] = []
    last_end = -1e9
    prev_clean = ""

    for line in subs:
        if line.is_comment:
            continue
        cleaned = clean_sub_text(line.text)
        if not cleaned or cleaned == prev_clean:
            prev_clean = cleaned
            continue
        prev_clean = cleaned

        matches = sorted(set(m.group(0) for m in pattern.finditer(cleaned)))
        if not matches:
            continue

        st = max(0.0, (line.start / 1000.0) - pre_sec)
        en = max(st + 5.0, (line.end / 1000.0) + post_sec)
        if st < last_end + min_gap_sec:
            continue

        windows.append(
            Window(
                start_s=st,
                end_s=en,
                source="keyword",
                label=f"[{','.join(matches)}] {cleaned[:75]}",
            )
        )
        last_end = en
        if len(windows) >= max_clips:
            break

    return windows


def find_audio_spike_windows(
    url: str,
    pre_sec: float,
    post_sec: float,
    min_gap_sec: float,
    max_clips: int,
    spike_boost_db: float = 8.0,
    ytdlp_bin: str = "yt-dlp",
    cookies: str | None = None,
    extractor_args: str | None = None,
) -> list[Window]:
    low_a_cmd = [
        *ytdlp_base_cmd(ytdlp_bin, cookies, extractor_args),
        "-g",
        "-f", "ba[abr<=64]/ba/worstaudio",
        url,
    ]
    a_res = subprocess.run(low_a_cmd, capture_output=True, text=True, check=True)
    a_lines = [ln.strip() for ln in a_res.stdout.splitlines() if ln.strip().startswith("http")]
    if not a_lines:
        raise RuntimeError("No audio stream URL returned for audio-spike scan.")
    audio_stream = a_lines[-1]

    ff_cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-reconnect", "1",
        "-reconnect_streamed", "1",
        "-reconnect_delay_max", "5",
        "-i", audio_stream,
        "-vn",
        "-ac", "1",
        "-ar", "8000",
        "-af", "asetnsamples=8000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
        "-f", "null",
        "-",
    ]
    proc = subprocess.run(ff_cmd, capture_output=True, text=True, check=True)

    pts_sec: float | None = None
    samples: list[tuple[float, float]] = []
    for line in proc.stdout.splitlines():
        pts_m = re.search(r"pts_time:([0-9.]+)", line)
        if pts_m:
            pts_sec = float(pts_m.group(1))
            continue
        rms_m = re.search(r"lavfi\.astats\.Overall\.RMS_level=([-0-9.]+|inf|-inf)", line)
        if rms_m and pts_sec is not None:
            val_str = rms_m.group(1)
            if val_str not in ("inf", "-inf"):
                samples.append((pts_sec, float(val_str)))
            pts_sec = None

    if not samples:
        return []

    rms_vals = sorted(v for _, v in samples)
    median_rms = rms_vals[len(rms_vals) // 2]
    threshold = median_rms + spike_boost_db

    peaks = sorted(
        [(t, db) for t, db in samples if db >= threshold],
        key=lambda x: x[1],
        reverse=True,
    )

    windows: list[Window] = []
    for t, db in peaks:
        st = max(0.0, t - pre_sec)
        en = max(st + 5.0, t + post_sec)
        if any(not (en + min_gap_sec <= w.start_s or st >= w.end_s + min_gap_sec) for w in windows):
            continue
        windows.append(
            Window(
                start_s=st,
                end_s=en,
                source="audio-spike",
                label=f"RMS={db:.1f}dB (med={median_rms:.1f}dB)",
            )
        )
        if len(windows) >= max_clips:
            break

    windows.sort(key=lambda w: w.start_s)
    return windows


def parse_custom_cuts(cuts: list[str]) -> list[Window]:
    windows: list[Window] = []
    for idx, spec in enumerate(cuts, start=1):
        if "-" not in spec:
            raise ValueError(f"Cut '{spec}' must use START-END format (e.g. 00:12:10-00:12:35).")
        raw_start, raw_end = spec.split("-", 1)
        st = parse_time_to_sec(raw_start)
        en = parse_time_to_sec(raw_end)
        if en <= st:
            raise ValueError(f"Cut '{spec}' has end <= start.")
        windows.append(
            Window(start_s=st, end_s=en, source="custom-cut", label=f"custom #{idx}")
        )
    return windows


def merge_windows(windows: list[Window], min_gap_sec: float, max_clips: int) -> list[Window]:
    ordered = sorted(windows, key=lambda w: w.start_s)
    merged: list[Window] = []
    for w in ordered:
        if merged and w.start_s < merged[-1].end_s + min_gap_sec:
            if merged[-1].source != w.source and "merged" not in merged[-1].source:
                merged[-1].source = f"{merged[-1].source}+{w.source}"
                merged[-1].label = f"{merged[-1].label} | {w.label}"
            merged[-1].end_s = max(merged[-1].end_s, w.end_s)
        else:
            merged.append(w)
    return merged[:max_clips]


def verify_has_video(path: Path) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError(f"Output file missing or empty: {path}")
    probe = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=codec_name,width,height",
            "-of", "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0 or not probe.stdout.strip():
        path.unlink(missing_ok=True)
        raise RuntimeError(f"No video stream in {path.name} (audio-only output removed).")


def slice_from_streams(
    video_url: str,
    audio_url: str,
    start_s: float,
    end_s: float,
    out_file: Path,
    delogo: str | None = None,
    shorts_916: bool = False,
    watermark: Path | None = None,
    wm_pos: str = "bottom-right",
    wm_alpha: float = 0.75,
    wm_width: int = 220,
    reencode: bool = False,
) -> None:
    duration = end_s - start_s
    needs_vf = bool(delogo or shorts_916 or watermark or reencode)

    input_args = [
        "-reconnect", "1",
        "-reconnect_streamed", "1",
        "-reconnect_delay_max", "5",
        "-i", video_url,
        "-reconnect", "1",
        "-reconnect_streamed", "1",
        "-reconnect_delay_max", "5",
        "-i", audio_url,
    ]
    if watermark:
        input_args.extend(["-loop", "1", "-i", str(watermark)])

    trim_args = [
        "-ss", fmt_sec(start_s),
        "-t", f"{duration:.3f}",
    ]

    if not needs_vf:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
            *input_args,
            *trim_args,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "copy",
            "-movflags", "+faststart",
            str(out_file),
        ]
    else:
        v_filters: list[str] = []
        if delogo:
            v_filters.append(f"delogo={delogo}")
        if shorts_916:
            v_filters.append(
                "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:flags=lanczos,setsar=1"
            )

        base_chain = ",".join(v_filters) if v_filters else "null"
        x_expr, y_expr = WM_POSITIONS.get(wm_pos, WM_POSITIONS["bottom-right"])
        clamped_alpha = max(0.05, min(1.0, wm_alpha))

        if watermark:
            fc = (
                f"[0:v]{base_chain}[base];"
                f"[2:v]format=rgba,scale={wm_width}:-1,colorchannelmixer=aa={clamped_alpha:.2f}[wm];"
                f"[base][wm]overlay={x_expr}:{y_expr}:shortest=1[vout]"
            )
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
                *input_args,
                *trim_args,
                "-filter_complex", fc,
                "-map", "[vout]", "-map", "1:a:0",
                "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart",
                str(out_file),
            ]
        else:
            cmd = [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
                *input_args,
                *trim_args,
                "-vf", base_chain,
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart",
                str(out_file),
            ]

    try:
        proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"ffmpeg failed for {out_file.name}:\n{exc.stderr.strip()}") from exc

    try:
        verify_has_video(out_file)
    except RuntimeError as exc:
        err_tail = (proc.stderr or "").strip()
        detail = f"\nffmpeg stderr:\n{err_tail}" if err_tail else ""
        raise RuntimeError(f"{exc}{detail}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fast thriller scene finder, watermark handler, and direct-stream slicer."
    )
    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument(
        "--mode",
        choices=["keywords", "audio-spikes", "hybrid", "cuts"],
        default="keywords",
        help="Detection or slicing mode (default: keywords)",
    )
    parser.add_argument("--cuts", nargs="+", default=[], help="Custom ranges like 00:12:10-00:12:35")
    parser.add_argument("--lang", default="hi", help="Subtitle language code (default: hi)")
    parser.add_argument("--keywords", nargs="+", default=DEFAULT_KEYWORDS, help="Thriller keywords")
    parser.add_argument("--pre", type=float, default=6.0, help="Seconds before hit (default: 6)")
    parser.add_argument("--post", type=float, default=14.0, help="Seconds after hit (default: 14)")
    parser.add_argument("--min-gap", type=float, default=25.0, help="Minimum gap between clips (default: 25)")
    parser.add_argument("--spike-db", type=float, default=8.0, help="dB above median RMS for spike (default: 8.0)")
    parser.add_argument("--max-clips", type=int, default=6, help="Max clips to export (default: 6)")
    parser.add_argument("--max-res", type=int, default=1080, help="Max video height (default: 1080)")
    parser.add_argument("--ytdlp-bin", default="yt-dlp", help="Path or name of yt-dlp binary (default: yt-dlp)")
    parser.add_argument("--cookies", default=None, help="Path to Netscape cookies.txt file")
    parser.add_argument("--extractor-args", default=None, help="Extra --extractor-args string for yt-dlp")
    parser.add_argument("--delogo", default=None, help="FFmpeg delogo box x:y:w:h (e.g. 25:25:180:120)")
    parser.add_argument("--shorts-916", action="store_true", help="Crop/scale to 1080x1920 vertical 9:16")
    parser.add_argument("--watermark", type=Path, default=None, help="Path to your watermark PNG")
    parser.add_argument(
        "--wm-text",
        default=DEFAULT_WM_TEXT,
        help=f"Render text watermark PNG via Pillow (default: {DEFAULT_WM_TEXT})",
    )
    parser.add_argument(
        "--wm-pos",
        choices=list(WM_POSITIONS.keys()),
        default="bottom-right",
        help="Your watermark position (default: bottom-right)",
    )
    parser.add_argument("--wm-alpha", type=float, default=0.75, help="Your watermark opacity 0.05-1.0 (default: 0.75)")
    parser.add_argument("--wm-width", type=int, default=220, help="Your watermark width in px (default: 220)")
    parser.add_argument("--reencode", action="store_true", help="Re-encode even without filters")
    parser.add_argument("--work-dir", default="clip_work", help="Working directory")
    parser.add_argument("--dry-run", action="store_true", help="Print windows without cutting video")
    args = parser.parse_args()

    work_dir = Path(args.work_dir)
    windows: list[Window] = []

    if args.mode == "cuts":
        windows = parse_custom_cuts(args.cuts)
    else:
        if args.mode in ("keywords", "hybrid"):
            sub_file = fetch_subtitles(
                args.url, args.lang, work_dir / "subs",
                ytdlp_bin=args.ytdlp_bin, cookies=args.cookies, extractor_args=args.extractor_args,
            )
            windows.extend(
                find_keyword_windows(
                    sub_file, args.keywords, args.pre, args.post, args.min_gap, args.max_clips
                )
            )
        if args.mode in ("audio-spikes", "hybrid"):
            windows.extend(
                find_audio_spike_windows(
                    args.url, args.pre, args.post, args.min_gap, args.max_clips, args.spike_db,
                    ytdlp_bin=args.ytdlp_bin, cookies=args.cookies, extractor_args=args.extractor_args,
                )
            )
        windows = merge_windows(windows, min_gap_sec=args.min_gap, max_clips=args.max_clips)

    print(f"Mode={args.mode} | Windows found={len(windows)}")
    for idx, w in enumerate(windows, start=1):
        print(f"[{idx:02d}] {fmt_sec(w.start_s)} -> {fmt_sec(w.end_s)} | {w.source} | {w.label}")

    if args.dry_run or not windows:
        return

    with tempfile.TemporaryDirectory(prefix="wm_tmp_") as tmp_dir:
        wm_path = args.watermark
        if wm_path is None and args.wm_text:
            wm_path = build_text_watermark_png(args.wm_text, Path(tmp_dir) / "wm.png")

        video_url, audio_url = get_stream_urls(
            args.url, max_res=args.max_res,
            ytdlp_bin=args.ytdlp_bin, cookies=args.cookies, extractor_args=args.extractor_args,
        )
        clips_dir = work_dir / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)

        for idx, w in enumerate(windows, start=1):
            out_path = clips_dir / f"clip_{idx:02d}_{int(w.start_s)}s_{int(w.end_s)}s.mp4"
            print(f"Slicing {out_path.name}...")
            try:
                slice_from_streams(
                    video_url=video_url,
                    audio_url=audio_url,
                    start_s=w.start_s,
                    end_s=w.end_s,
                    out_file=out_path,
                    delogo=args.delogo,
                    shorts_916=args.shorts_916,
                    watermark=wm_path,
                    wm_pos=args.wm_pos,
                    wm_alpha=args.wm_alpha,
                    wm_width=args.wm_width,
                    reencode=args.reencode,
                )
            except (subprocess.CalledProcessError, RuntimeError) as err:
                print(f"Stream/encode issue on {out_path.name} ({err}); refreshing URLs and retrying...")
                video_url, audio_url = get_stream_urls(
                    args.url, max_res=args.max_res,
                    ytdlp_bin=args.ytdlp_bin, cookies=args.cookies, extractor_args=args.extractor_args,
                )
                slice_from_streams(
                    video_url=video_url,
                    audio_url=audio_url,
                    start_s=w.start_s,
                    end_s=w.end_s,
                    out_file=out_path,
                    delogo=args.delogo,
                    shorts_916=args.shorts_916,
                    watermark=wm_path,
                    wm_pos=args.wm_pos,
                    wm_alpha=args.wm_alpha,
                    wm_width=args.wm_width,
                    reencode=args.reencode,
                )


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
