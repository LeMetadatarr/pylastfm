"""Last.fm artist catalog crawler.

Iterates ~200 music tags via ``tag.getTopArtists``, enriching each artist via
``artist.getInfo``. Requires the ``LASTFM_API_KEY`` environment variable — if
unset, the crawl does nothing (matching the original's early-exit-with-error
rather than raising).

Pagination is a nested walk (tag × page) capped by Last.fm's own
``totalPages`` attribute or ``MAX_PAGES_PER_TAG``, whichever is smaller — not
the engine's offset/short-page shape — so :meth:`fetch` is overridden
directly. The cursor is ``{"tag_idx": i, "tag_page": p}``.

Deduplication is by artist **name** (case-insensitively), not by the engine's
``id_field`` (mbid), because many artists have no mbid: the original scanned
already-written rows for ``name`` at startup and skipped repeats regardless
of mbid. :meth:`run` is overridden to reproduce that exact scan into
``self._seen_names`` before delegating to the engine loop; ``id_field="mbid"``
is kept in addition as a (harmless, redundant) cross-check consistent with
other artist scrapers in this codebase (e.g. ``musicbrainz_artists``).

A failed request is repeated. A tag page that stays failed stops the run, so
the checkpoint keeps it and the next run asks again. A refused key or a
lasting rate limit stops the run anywhere. Another failure of
``artist.getInfo`` gives the row of the tag list.

Environment:
    LASTFM_API_KEY  - required, from https://www.last.fm/api/account/create

Run it::

    LASTFM_API_KEY=xxx python -m harvestkit lastfm_artists [--output DIR] [--delay SECS]
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from harvestkit.checkpoint import default_output_dir
from harvestkit.engine import Source, _HttpMixin, register, run_cli

LOG = logging.getLogger("metadatarr.scrapers")

BASE = "https://ws.audioscrobbler.com/2.0/"
PAGE_SIZE = 50  # max per Last.fm tag.getTopArtists page
MAX_PAGES_PER_TAG = 20  # 20 x 50 = 1000 top artists per tag
ATTEMPTS = 3
# https://www.last.fm/api/errorcodes
BAD_KEY_ERRORS = {4, 10, 26}
RATE_LIMIT_ERROR = 29
TEMPORARY_ERRORS = {8, 11, 16}

# ~200 tags covering all major music genres + moods + eras
TAGS = [
    # Main genres
    "rock", "pop", "jazz", "classical", "electronic", "hip-hop", "r&b",
    "country", "folk", "blues", "metal", "punk", "reggae", "soul", "funk",
    "indie", "alternative", "dance", "house", "techno", "trance", "ambient",
    "experimental", "avant-garde", "gospel", "opera", "acoustic", "new age",
    # Sub-genres
    "death metal", "black metal", "heavy metal", "thrash metal", "doom metal",
    "progressive rock", "post-rock", "art rock", "classic rock", "hard rock",
    "soft rock", "psychedelic", "shoegaze", "dream pop", "britpop",
    "post-punk", "new wave", "synthpop", "darkwave", "industrial",
    "deep house", "progressive house", "tech house", "drum and bass",
    "dubstep", "electro", "minimal", "breakbeat", "jungle", "garage",
    "trap", "grime", "lo-fi", "boom bap", "conscious hip-hop",
    "bluegrass", "americana", "outlaw country", "nashville", "tejano",
    "bossa nova", "samba", "salsa", "cumbia", "flamenco", "fado",
    "afrobeats", "afropop", "highlife", "juju", "soukous", "kwaito",
    "k-pop", "j-pop", "j-rock", "c-pop", "mandopop", "cantopop",
    "bolero", "tango", "merengue", "bachata", "vallenato",
    "celtic", "folk rock", "world music", "latin jazz", "nu jazz",
    "smooth jazz", "bebop", "free jazz", "swing", "big band",
    "baroque", "romantic", "contemporary classical", "minimalism",
    "film score", "video game music", "musical theatre", "choral",
    "trip-hop", "downtempo", "chillout", "lounge", "rave",
    "noise", "post-metal", "sludge", "stoner rock", "grunge",
    "emo", "screamo", "hardcore", "metalcore", "deathcore",
    "power metal", "symphonic metal", "gothic metal", "folk metal",
    "ska", "rocksteady", "dub", "dancehall", "roots reggae",
    "gospel", "spiritual", "christian", "worship",
    "comedy", "spoken word", "poetry", "children music",
    # Moods/descriptors
    "melancholy", "uplifting", "energetic", "chill", "romantic", "aggressive",
    "atmospheric", "dark", "happy", "sad",
    # Eras
    "60s", "70s", "80s", "90s", "2000s", "2010s",
]


def _int(val: Any) -> Optional[int]:
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _end_last_line(path: Path) -> None:
    """Drop a last line that a stopped run cut, so that its record is fetched
    again; end a whole one."""
    with path.open("rb+") as fh:
        data = fh.read()
        tail = data[data.rfind(b"\n") + 1:]
        if not tail:
            return
        try:
            json.loads(tail)
        except ValueError:  # covers a cut UTF-8 letter
            fh.truncate(len(data) - len(tail))
        else:
            fh.write(b"\n")


class LastfmError(RuntimeError):
    """A request without a usable answer. ``fatal`` means that no other
    request can succeed either: a refused key or a rate limit."""

    def __init__(self, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal


@register
class LastfmArtistsSource(_HttpMixin, Source):
    name = "lastfm_artists"
    id_field = "mbid"
    default_delay = 0.25  # Last.fm allows 5 req/s

    base = BASE
    accept = "application/json"

    def __init__(self, *, delay: Optional[float] = None) -> None:
        super().__init__(delay=delay)
        self._api_key = os.environ.get("LASTFM_API_KEY", "").strip()
        self._seen_names: set = set()

    def initial_cursor(self) -> Dict[str, int]:
        return {"tag_idx": 0, "tag_page": 1}

    def _api(self, method: str, **params: Any) -> Dict[str, Any]:
        """The answer of *method*, or :class:`LastfmError`."""
        for attempt in range(1, ATTEMPTS + 1):
            self.throttle.wait()
            code = status = None
            try:
                r = self.session().get(
                    self.base,
                    params={"method": method, "api_key": self._api_key,
                            "format": "json", **params},
                    timeout=20,
                )
                status = r.status_code
                data = r.json() if status == 200 or r.content.startswith(b"{") else {}
                code = data.get("error")
                if status == 200 and code is None:
                    return data
                failure = f"error {code}: {data.get('message')}" if code else f"HTTP {status}"
            except Exception as exc:
                # the error quotes the request URL, which holds the key
                failure = re.sub(r"(api_key=)[^&\s'\"]*", r"\1***", str(exc))
            LOG.warning("[%s] %s: %s (attempt %d/%d)",
                        self.name, method, failure, attempt, ATTEMPTS)
            limited = status == 429 or code == RATE_LIMIT_ERROR
            bad_key = status in (401, 403) or code in BAD_KEY_ERRORS
            temporary = (limited or code in TEMPORARY_ERRORS or status is None
                         or (code is None and (status == 200 or status >= 500)))
            if bad_key or not temporary or attempt == ATTEMPTS:
                break
            time.sleep(30 if limited else attempt)
        raise LastfmError(f"{method}: {failure}", fatal=bad_key or limited)

    def _parse_artist_info(self, info: Dict[str, Any]) -> Dict[str, Any]:
        artist = info.get("artist") or {}
        stats = artist.get("stats") or {}
        tags = artist.get("tags") or {}
        bio = artist.get("bio") or {}
        similar = artist.get("similar") or {}

        tag_list = [t.get("name") for t in (tags.get("tag") or []) if t.get("name")]
        similar_list = [s.get("name") for s in (similar.get("artist") or []) if s.get("name")]

        summary = bio.get("summary") or ""
        if "<a href" in summary:
            summary = summary[:summary.find("<a href")].strip()

        return {
            "mbid": artist.get("mbid") or None,
            "name": artist.get("name"),
            "url": artist.get("url"),
            "listeners": _int(stats.get("listeners")),
            "playcount": _int(stats.get("playcount")),
            "tags": tag_list[:15],
            "similar_artists": similar_list[:10],
            "bio_summary": summary[:600] if summary else None,
            "entity_type": "musician",
        }

    def fetch(self, cursor: Dict[str, int]):
        if not self._api_key:
            raise LastfmError("set the LASTFM_API_KEY environment variable", fatal=True)

        tag_idx = int(cursor.get("tag_idx", 0))
        tag_page = int(cursor.get("tag_page", 1))
        if tag_idx >= len(TAGS):
            return [], None
        tag = TAGS[tag_idx]

        data = self._api("tag.gettopartists", tag=tag, limit=PAGE_SIZE, page=tag_page)
        top = data.get("topartists") or {}
        artists: List[Dict[str, Any]] = top.get("artist") or []
        attrs = top.get("@attr") or {}

        if not artists:
            next_tag = tag_idx + 1
            return [], ({"tag_idx": next_tag, "tag_page": 1} if next_tag < len(TAGS) else None)

        rows: List[Dict[str, Any]] = []
        for a in artists:
            name = a.get("name")
            if not name or name.lower() in self._seen_names:
                continue
            self._seen_names.add(name.lower())

            try:
                info_data = self._api("artist.getinfo", artist=name, autocorrect=1)
            except LastfmError as exc:
                if exc.fatal:
                    raise
                info_data = None
            if info_data:
                parsed = self._parse_artist_info(info_data)
            else:
                parsed = {
                    "mbid": a.get("mbid") or None,
                    "name": name,
                    "url": a.get("url"),
                    "listeners": _int(a.get("listeners")),
                    "playcount": None,
                    "tags": [tag],
                    "similar_artists": [],
                    "bio_summary": None,
                    "entity_type": "musician",
                }
            rows.append(parsed)

        total_pages = int(attrs.get("totalPages", tag_page))
        if tag_page >= total_pages or tag_page >= MAX_PAGES_PER_TAG:
            next_tag = tag_idx + 1
            next_cursor = {"tag_idx": next_tag, "tag_page": 1} if next_tag < len(TAGS) else None
        else:
            next_cursor = {"tag_idx": tag_idx, "tag_page": tag_page + 1}
        return rows, next_cursor

    def run(self, output_dir=None, *, limit: int = 0) -> int:
        out_dir = output_dir or default_output_dir()
        dataset_path = out_dir / f"{self.dataset_name or self.name}.jsonl"
        self._seen_names = set()
        if dataset_path.exists():
            _end_last_line(dataset_path)
            with dataset_path.open(encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        if obj.get("name"):
                            self._seen_names.add(obj["name"].lower())
                    except Exception:
                        pass
        return super().run(output_dir, limit=limit)


if __name__ == "__main__":
    raise SystemExit(run_cli(LastfmArtistsSource))
