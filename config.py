import os
from pathlib import Path

class Config:
    OUTPUT_DIR = Path("output")
    CACHE_DIR = Path("cache")
    CLIPS_FILE = "clips.txt"
    DEFAULT_FORMAT = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best"
    
    @staticmethod
    def ensure_dirs():
        Config.OUTPUT_DIR.mkdir(exist_ok=True)
        Config.CACHE_DIR.mkdir(exist_ok=True)
