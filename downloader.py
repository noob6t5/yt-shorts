import yt_dlp
import os
from pathlib import Path
from tqdm import tqdm
from config import Config
from logger import setup_logger

logger = setup_logger()

def download_video(url: str, output_path: str) -> bool:
    """Download video using yt-dlp with robust options."""
    ydl_opts = {
        'format': Config.DEFAULT_FORMAT,
        'outtmpl': str(output_path),  # Ensure string
        'progress_hooks': [lambda d: tqdm.write(str(d.get('status', ''))) if d.get('status') == 'downloading' else None],
        'retries': 5,
        'fragment_retries': 5,
        'extractor_retries': 5,
        'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36',
        'http_headers': {
            'Accept-Language': 'en-US,en;q=0.9',
        },
        'quiet': False,
        'no_warnings': False,
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        return True
    except Exception as e:
        logger.error(f"Download failed: {e}")
        return False
