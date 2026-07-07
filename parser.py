import re
from typing import List, Tuple

def parse_clips_file(file_path: str) -> List[Tuple[str, str]]:
    """Parse clips.txt into list of (start, end) timestamps."""
    clips = []
    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            match = re.match(r'(\d+:\d+)-(\d+:\d+)', line)
            if match:
                clips.append((match.group(1), match.group(2)))
    return clips

def timestamp_to_seconds(ts: str) -> int:
    """Convert MM:SS to seconds."""
    parts = ts.split(':')
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    return 0
