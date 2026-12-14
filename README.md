# YT Shorts Clipper

A tool to download YouTube videos and extract clips based on timestamps in clips.txt.

## Installation

```bash
pip install -r requirements.txt
pip install -U yt-dlp   # Keep yt-dlp updated — YouTube changes often!
sudo apt install ffmpeg  # or equivalent for your OS
```

## Usage

1. Edit `clips.txt` with timestamps like:
   ```
   11:23-11:34
   15:20-15:55
   ```

2. Run:
   ```bash
   python shorts.py "https://www.youtube.com/watch?v=VIDEO_ID"
   ```

Clips saved in `output/` directory.

## Features
- Downloads video once
- Cuts multiple clips efficiently with FFmpeg
- Progress bars
- Logging


## ANother Cliiper of movie auto 

python3 clip_hunter.py "https://youtu.be/d4o8feCzTFU" \
  --mode keywords \
  --lang hi \
  --keywords-file keywords.txt \
  --max-clips 6 \
  --shorts-916 \
  --delogo 25:25:180:120 \
  --wm-pos bottom-right \
  --wm-alpha 0.75
