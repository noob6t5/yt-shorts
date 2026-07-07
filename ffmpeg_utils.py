import subprocess
from pathlib import Path
from config import Config
from logger import setup_logger
from parser import timestamp_to_seconds

logger = setup_logger()

def cut_clip(input_file: str, start: str, end: str, output_file: str, watermark_text: str = "techclips-z2x") -> bool:
    """Cut a clip using FFmpeg with watermark."""
    start_sec = timestamp_to_seconds(start)
    end_sec = timestamp_to_seconds(end)
    duration = end_sec - start_sec
   
    # Watermark: Channel name + credit in bottom right
    drawtext = (
        f"drawtext=text='{watermark_text} • Credit of this video goes to Original Owner':"
        f"fontcolor=white:fontsize=26:box=1:boxcolor=black@0.65:"
        f"boxborderw=8:x=w-tw-30:y=h-th-30"
    )
   
    cmd = [
        'ffmpeg', '-y',
        '-ss', str(start_sec),
        '-i', input_file,
        '-t', str(duration),
        '-vf', drawtext,
        '-c:v', 'libx264', '-crf', '23',
        '-c:a', 'copy',
        output_file
    ]
   
    try:
        subprocess.run(cmd, check=True, capture_output=True)
        logger.info(f"Created clip with watermark: {output_file}")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg error: {e.stderr.decode()}")
        return False


def make_vertical_shorts(input_file: str, output_file: str) -> bool:
    """Convert to proper YouTube Shorts format (9:16 vertical) - High Quality."""
    # Professional vertical conversion + watermark (only one watermark)
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=decrease,"   # Fit to 9:16
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black,"         # Center with black bars
        "drawtext=text='techclips-z2x • Credit of this video goes to Original Owner':"
        "fontcolor=white:fontsize=26:box=1:boxcolor=black@0.65:"
        "boxborderw=8:x=w-tw-30:y=h-th-60"                       # Watermark in vertical
    )
    
    cmd = [
        'ffmpeg', '-y', '-i', input_file,
        '-vf', vf,
        '-c:v', 'libx264',
        '-crf', '18',           # High quality
        '-preset', 'medium',
        '-c:a', 'aac',
        '-b:a', '128k',
        '-movflags', '+faststart',
        output_file
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
        logger.info(f"Created vertical Shorts-ready clip: {output_file}")
        return True
    except Exception as e:
        logger.error(f"Vertical conversion failed: {e}")
        return False
