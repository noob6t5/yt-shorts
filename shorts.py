#!/usr/bin/env python3
import sys
import argparse
from pathlib import Path
from rich.console import Console

# Add current directory to path for direct script execution
sys.path.insert(0, str(Path(__file__).parent))

from config import Config
from parser import parse_clips_file
from downloader import download_video
from ffmpeg_utils import cut_clip, make_vertical_shorts
from logger import setup_logger

logger = setup_logger()
console = Console()

def main():
    parser = argparse.ArgumentParser(description="YouTube Shorts Clipper")
    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument("--vertical", action="store_true", help="Convert clips to vertical Shorts format")
    args = parser.parse_args()

    Config.ensure_dirs()

    # Download full video
    video_id = extract_video_id(args.url)
    video_path = Config.CACHE_DIR / f"{video_id}.mp4"
    
    if not video_path.exists():
        console.print(f"[bold]Downloading video...[/bold]")
        if not download_video(args.url, str(video_path)):
            console.print("[red]Download failed![/red]")
            return
    else:
        console.print("[green]Using cached video.[/green]")

    # Parse clips
    clips = parse_clips_file(Config.CLIPS_FILE)
    if not clips:
        console.print("[yellow]No clips found in clips.txt[/yellow]")
        return

    console.print(f"[bold]Processing {len(clips)} clips...[/bold]")

    for i, (start, end) in enumerate(clips):
        clip_name = f"clip_{video_id}_{start.replace(':', '')}-{end.replace(':', '')}.mp4"
        output_path = Config.OUTPUT_DIR / clip_name
        
        console.print(f"[cyan]Cutting clip {i+1}: {start}-{end}[/cyan]")
        
        # Watermark with your channel
        watermark = "techclips-z2x"
        if cut_clip(str(video_path), start, end, str(output_path), watermark_text=watermark):
            if args.vertical:
                vertical_path = output_path.with_name(f"vertical_{output_path.name}")
                make_vertical_shorts(str(output_path), str(vertical_path))
            console.print(f"[green]✓ Clip saved: {output_path}[/green]")

def extract_video_id(url: str) -> str:
    """Simple video ID extraction."""
    import re
    match = re.search(r'(?:v=|youtu\.be/)([a-zA-Z0-9_-]{11})', url)
    return match.group(1) if match else "video"

if __name__ == "__main__":
    main()
