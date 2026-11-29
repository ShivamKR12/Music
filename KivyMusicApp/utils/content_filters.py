"""Content-quality filters for recommendations, shelves, search and queues.

AI-generated tracks and tutorial/how-to videos are noise in a music player.
They are filtered by default; the AI filter can be disabled in Settings for
users who explicitly want to see AI-generated music.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, List

_AI_RE = re.compile(
    r"(?i)\b(ai|suno|udio|ai[- ]?song|ai[- ]?music|ai[- ]?cover|"
    r"ai[- ]?generated|generated[- ]?by[- ]?ai|synthetic[- ]?voice)\b"
)

_NON_MUSIC_RE = re.compile(
    r"(?i)\b(tutorial|how[- ]?to|howto|step[- ]?by[- ]?step|"
    r"vlog|unboxing|lecture)\b"
)

# Long jukeboxes / full-album compilations are not songs. 15 minutes is a
# generous upper bound for a real track; titles catch shorter mixes too.
MAX_SONG_SECONDS = 15 * 60
_COMPILATION_RE = re.compile(
    r"(?i)\b(full\s+album|jukebox|non[- ]?stop|compilation|greatest\s+hits|"
    r"top\s+\d+\s+songs|best\s+of|audio\s+mix|mega\s+mix|mixed\s+songs|"
    r"playlist\s*\(|\d+\+\s*hours?)\b"
)


def _field(track: Any, key: str) -> str:
    if isinstance(track, dict):
        return str(track.get(key) or "")
    return str(getattr(track, key, "") or "")


def is_ai_generated(track: Any) -> bool:
    """True when title/artist/channel/description advertises AI-generated audio."""
    haystack = " ".join(
        _field(track, key)
        for key in ("title", "artist", "channel", "description", "album")
    )
    return bool(_AI_RE.search(haystack))


def is_non_music_video(track: Any) -> bool:
    """True for tutorial/how-to videos mislabeled as songs."""
    media_type = _field(track, "media_type").lower()
    if media_type == "podcast":
        return False
    haystack = " ".join(
        _field(track, key) for key in ("title", "artist", "channel", "description")
    )
    return bool(_NON_MUSIC_RE.search(haystack))


def is_compilation(track: Any) -> bool:
    """True for hour-long jukeboxes / full-album compilations, not real songs."""
    media_type = _field(track, "media_type").lower()
    if media_type == "podcast":
        return False
    try:
        duration = float(_field(track, "duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    if duration > MAX_SONG_SECONDS:
        return True
    return bool(_COMPILATION_RE.search(_field(track, "title")))


def filter_tracks(
    tracks: Iterable[Any],
    include_ai: bool = False,
    filter_non_music: bool = True,
    filter_compilations: bool = True,
) -> List[Any]:
    """Return tracks with tutorials, compilations and (optionally) AI songs removed."""
    result = []
    for track in tracks or []:
        if filter_non_music and is_non_music_video(track):
            continue
        if filter_compilations and is_compilation(track):
            continue
        if not include_ai and is_ai_generated(track):
            continue
        result.append(track)
    return result
