import os
import re
import json
import ssl
import threading
import urllib.parse
import urllib.request
from kivy.clock import Clock
from services.logger import get_logger

logger = get_logger("LyricsService")

def _get_ssl_context():
    """Returns a permissive SSL context for Android/cross-platform HTTPS requests."""
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        return ctx
    except Exception:
        return None

def _http_get_json(url: str, params: dict = None, headers: dict = None, timeout: float = 6.0):
    """
    Robust HTTPS JSON fetcher supporting Android, Windows, and Linux.
    Prefers requests (with bundled CA certs / fallback verify=False) and falls back
    to urllib.request with a permissive SSL context so Android builds never fail on SSL verification.
    """
    headers = headers or {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) KivyMusicApp/2.0"}
    try:
        import requests
        import urllib3
        urllib3.disable_warnings()
        resp = requests.get(url, params=params, headers=headers, timeout=timeout, verify=False)
        if resp.status_code == 200:
            return resp.json()
    except Exception as req_exc:
        logger.debug("requests fetch skipped/failed (%s): %s", url, req_exc)

    try:
        full_url = url
        if params:
            full_url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        req = urllib.request.Request(full_url, headers=headers)
        ctx = _get_ssl_context()
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception as url_exc:
        logger.debug("urllib fetch failed (%s): %s", url, url_exc)

    return None

class LyricsResult(str):
    """
    Subclass of str providing backward-compatible string usage while attaching
    structured plain and synced lyric texts.
    """
    def __new__(cls, plain: str = "", synced: str = ""):
        text = plain if plain else (synced or "")
        obj = super().__new__(cls, text)
        obj.plain = plain or ""
        obj.synced = synced or ""
        return obj

def strip_lrc_tags(lrc_text: str) -> str:
    """Strips [mm:ss.xx] timestamp tags from LRC lyrics to produce clean plain text."""
    if not lrc_text:
        return ""
    time_tag_pattern = re.compile(r'\[\d{1,2}:\d{1,2}(?:\.\d{1,3})?\]')
    lines = [time_tag_pattern.sub('', line).strip() for line in lrc_text.splitlines()]
    return '\n'.join([l for l in lines if l])

def parse_lrc(lrc_text: str, timing_offset: float = 0.0):
    """
    Parses LRC-formatted text into a sorted list of (seconds: float, text: str) tuples.
    Supports single or multiple timestamp prefixes per line: [00:12.34][00:45.67] text.
    Applies timing_offset in seconds (shifts timestamps forward or backward).
    """
    if not lrc_text:
        return []
    time_tag_pattern = re.compile(r'\[(\d{1,2}):(\d{1,2}(?:\.\d{1,3})?)\]')
    parsed_lines = []
    for raw_line in lrc_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        matches = list(time_tag_pattern.finditer(line))
        if not matches:
            continue
        text = time_tag_pattern.sub('', line).strip()
        for m in matches:
            minutes = int(m.group(1))
            seconds = float(m.group(2))
            total_sec = max(0.0, minutes * 60.0 + seconds + timing_offset)
            parsed_lines.append((total_sec, text))
    parsed_lines.sort(key=lambda x: x[0])
    return parsed_lines

def parse_lrc_words(lrc_text: str, timing_offset: float = 0.0):
    """
    Parses word-by-word karaoke timestamps from enhanced LRC lines (<mm:ss.xx> word <mm:ss.xx>).
    Returns list of dicts: {"line_time": float, "words": [{"word": str, "time": float}]}
    Falls back gracefully to line-level timing if inline word timestamps are absent.
    """
    if not lrc_text:
        return []
    line_time_pattern = re.compile(r'\[(\d{1,2}):(\d{1,2}(?:\.\d{1,3})?)\]')
    word_time_pattern = re.compile(r'<(\d{1,2}):(\d{1,2}(?:\.\d{1,3})?)>')
    
    results = []
    for raw_line in lrc_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line_matches = list(line_time_pattern.finditer(line))
        if not line_matches:
            continue
        
        # Determine base line timestamp
        lm = line_matches[0]
        base_sec = max(0.0, int(lm.group(1)) * 60.0 + float(lm.group(2)) + timing_offset)
        text_content = line_time_pattern.sub('', line).strip()

        # Check for word-by-word timestamp tags
        word_matches = list(word_time_pattern.finditer(text_content))
        words_data = []
        if word_matches:
            # Segment text by word timestamp tags
            parts = word_time_pattern.split(text_content)
            # parts will alternate: [pre_text, min1, sec1, word1, min2, sec2, word2, ...]
            for wm in word_matches:
                w_sec = max(0.0, int(wm.group(1)) * 60.0 + float(wm.group(2)) + timing_offset)
                # Find associated text following the tag
                words_data.append({"time": w_sec, "tag": wm.group(0)})
        else:
            # Plain line without word-level tags
            for w in text_content.split():
                words_data.append({"time": base_sec, "word": w})

        results.append({
            "line_time": base_sec,
            "text": text_content,
            "words": words_data
        })
    results.sort(key=lambda x: x["line_time"])
    return results

def romanize_text(text: str) -> str:
    """
    Provides fallback romanization / clean latin transliteration for international text.
    Handles basic accent stripping and whitespace normalization.
    """
    if not text:
        return ""
    import unicodedata
    nfkd_form = unicodedata.normalize('NFKD', text)
    return "".join([c for c in nfkd_form if not unicodedata.combining(c)]).strip()

def find_active_line_index(parsed_lines, elapsed: float) -> int:
    """
    Returns the 0-based index of the lyric line currently being sung given elapsed seconds.
    Returns 0 if before first timestamp, or -1 if parsed_lines is empty.
    """
    if not parsed_lines:
        return -1
    if elapsed < parsed_lines[0][0]:
        return 0
    active_idx = 0
    for idx, (t, _) in enumerate(parsed_lines):
        if elapsed >= t:
            active_idx = idx
        else:
            break
    return active_idx

def get_cache_dir():
    from kivy.app import App
    from kivy.utils import platform
    app = App.get_running_app()
    if platform == 'android' and app:
        path = os.path.join(app.user_data_dir, 'cache')
    else:
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'cache')
    os.makedirs(path, exist_ok=True)
    return path

def clean_song_title(title: str) -> str:
    """Strip YouTube/Music-video fluff so LRCLIB queries actually match.

    Handles the app's real titles, e.g.
    ``Maati - MC Square (8D Audio) | Use Headphones | Darken Nights`` -> ``Maati``.
    """
    if not title:
        return ""
    cleaned = str(title).split("|")[0]
    cleaned = re.sub(r"[\(\[\{].*?[\)\]\}]", "", cleaned)
    cleaned = re.sub(
        r"(?i)\b(official|video|audio|remix|hd|hq|4k|lyrics?|full\s+song|8d|headphones|"
        r"use|darken|nights?|visualizer|cover|live|performance|feat\.?|ft\.?)\b",
        "",
        cleaned,
    )
    # Titles are frequently stored as "Song - Artist"; keep the song name only.
    if " - " in cleaned:
        parts = [p.strip() for p in cleaned.split(" - ") if p.strip()]
        if len(parts) > 1 and len(parts[0]) >= 2:
            cleaned = parts[0]
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -_|")
    return cleaned or str(title).strip()

def get_cached_lyrics(video_id: str, cache_dir: str = None):
    """Retrieves cached lyrics text from disk if available."""
    if not video_id:
        return None
    if cache_dir is None:
        cache_dir = get_cache_dir()
    lpath = os.path.join(cache_dir, f"{video_id}_lyrics.txt")
    spath = os.path.join(cache_dir, f"{video_id}_synced.lrc")

    plain = ""
    synced = ""
    if os.path.exists(lpath) and os.path.isfile(lpath):
        try:
            with open(lpath, 'r', encoding='utf-8') as f:
                plain = f.read().strip()
        except Exception:
            pass

    if os.path.exists(spath) and os.path.isfile(spath):
        try:
            with open(spath, 'r', encoding='utf-8') as f:
                synced = f.read().strip()
        except Exception:
            pass

    if plain or synced:
        return LyricsResult(plain=plain or strip_lrc_tags(synced), synced=synced)
    return None

def save_cached_lyrics(video_id: str, lyrics_text: str, synced_text: str = None, cache_dir: str = None):
    """Persists plain and synced lyrics text to disk for offline access."""
    if not video_id:
        return
    if cache_dir is None:
        cache_dir = get_cache_dir()
    if lyrics_text:
        lpath = os.path.join(cache_dir, f"{video_id}_lyrics.txt")
        try:
            with open(lpath, 'w', encoding='utf-8') as f:
                f.write(lyrics_text)
        except Exception as e:
            logger.warning("Failed to cache plain lyrics: %s", e)

    if synced_text:
        spath = os.path.join(cache_dir, f"{video_id}_synced.lrc")
        try:
            with open(spath, 'w', encoding='utf-8') as f:
                f.write(synced_text)
        except Exception as e:
            logger.warning("Failed to cache synced lyrics: %s", e)

def fetch_lyrics_sync(title: str, artist: str = "", video_id: str = None, cache_dir: str = None, local_path: str = None):
    """
    Synchronously fetches multi-language lyrics:
    1. Checks local sidecar .lrc file alongside offline track if local_path exists.
    2. Checks persistent cache on disk.
    3. Queries LRCLIB public API (supports multilingual plain & synced lyrics).
    4. Fallback queries Lyrics.ovh for romanized/international tracks.
    5. Caches retrieved lyrics and returns LyricsResult.
    """
    # 1. Check local sidecar .lrc file for offline audio
    if local_path and os.path.exists(local_path):
        base, _ = os.path.splitext(local_path)
        lrc_path = f"{base}.lrc"
        if os.path.exists(lrc_path) and os.path.isfile(lrc_path):
            try:
                with open(lrc_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read().strip()
                    if len(content) > 10:
                        return LyricsResult(plain=strip_lrc_tags(content), synced=content)
            except Exception:
                pass

    # 2. Check local persistent cache
    if video_id:
        cached = get_cached_lyrics(video_id, cache_dir)
        if cached:
            return cached

    clean_t = clean_song_title(title)
    clean_a = re.sub(r'(?i)\b(feat\.?|ft\.?)\b.*', '', artist).strip() if artist else ""

    def _candidate_score(item):
        """Prefer exact track-name matches and matching artists over fuzzy hits."""
        name = (item.get("trackName") or "").strip().lower()
        artist_val = (item.get("artistName") or "").strip().lower()
        score = 0
        target = clean_t.lower()
        if name == target:
            score += 5
        elif target and (target in name or name in target):
            score += 2
        if clean_a:
            a_target = clean_a.lower()
            if a_target and (a_target in artist_val or artist_val in a_target):
                score += 3
            elif set(a_target.split()) & set(artist_val.split()):
                score += 1
        if item.get("syncedLyrics"):
            score += 1
        return score

    # 3. Query LRCLIB with structured parameters first.
    strategies = []
    if clean_t and clean_a:
        strategies.append({"track_name": clean_t, "artist_name": clean_a})
    if clean_t:
        strategies.append({"track_name": clean_t})
        strategies.append({"q": f"{clean_t} {clean_a}".strip()})
        strategies.append({"q": clean_t})
    if title and title != clean_t:
        strategies.append({"q": title})

    for params in strategies:
        try:
            data = _http_get_json("https://lrclib.net/api/search", params=params, timeout=6.0)
            if not isinstance(data, list) or not data:
                continue
            data.sort(key=_candidate_score, reverse=True)
            for item in data:
                if _candidate_score(item) < 1 and "track_name" not in params:
                    continue
                synced = (item.get("syncedLyrics") or "").strip()
                plain = (item.get("plainLyrics") or "").strip()
                if (synced and len(synced) > 20) or (plain and len(plain) > 20):
                    if not plain and synced:
                        plain = strip_lrc_tags(synced)
                    if video_id:
                        save_cached_lyrics(video_id, plain, synced, cache_dir)
                    logger.info(
                        "Lyrics found via LRCLIB: %s - %s (query=%s, score=%d, synced=%s)",
                        item.get("trackName"), item.get("artistName"), params,
                        _candidate_score(item), bool(synced),
                    )
                    return LyricsResult(plain=plain, synced=synced)
        except Exception as exc:
            logger.debug("LRCLIB query %s failed: %s", params, exc)
            continue

    # 4. Fallback to Lyrics.ovh for romanized / international tracks
    if clean_t and clean_a:
        try:
            url_ovh = f"https://api.lyrics.ovh/v1/{urllib.parse.quote(clean_a)}/{urllib.parse.quote(clean_t)}"
            data_ovh = _http_get_json(url_ovh, timeout=5.0)
            if isinstance(data_ovh, dict):
                lyrics_ovh = (data_ovh.get("lyrics") or "").strip()
                if lyrics_ovh and len(lyrics_ovh) > 20:
                    if video_id:
                        save_cached_lyrics(video_id, lyrics_ovh, None, cache_dir)
                    logger.info("Lyrics found via Lyrics.ovh for %s - %s", clean_t, clean_a)
                    return LyricsResult(plain=lyrics_ovh, synced="")
        except Exception as ovh_exc:
            logger.debug("Lyrics.ovh query failed: %s", ovh_exc)

    logger.debug("No lyrics found for title=%r artist=%r", title, artist)
    return LyricsResult(plain="No lyrics found for this track.", synced="")

def fetch_lyrics_async(title: str, artist: str = "", video_id: str = None, cache_dir: str = None, on_success=None, local_path: str = None):
    """
    Asynchronously fetches multi-language lyrics in a background thread and dispatches
    the result safely onto the Kivy main thread.
    """
    def _worker():
        lyrics = fetch_lyrics_sync(title, artist, video_id, cache_dir, local_path)
        if on_success:
            Clock.schedule_once(lambda dt: on_success(lyrics), 0)

    threading.Thread(target=_worker, daemon=True).start()
