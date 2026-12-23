# Dataset fields
<!-- agent-hint
covers: the fields of one lastfm_artists row
source: pylastfm/harvest/lastfm_artists.py (_parse_artist_info, fetch)
generated: no
verify: python ../.github/scripts/check_examples.py
see: harvest.md
-->

The harvester writes one JSON object for each artist to `lastfm_artists.jsonl`.

| Field | Type | Meaning |
| :--- | :--- | :--- |
| `mbid` | string or null | MusicBrainz ID |
| `name` | string | Artist name, as Last.fm returns it |
| `requested_name` | string | Name in the tag list, before autocorrect |
| `url` | string or null | Last.fm page of the artist |
| `listeners` | integer or null | Number of listeners |
| `playcount` | integer or null | Number of plays |
| `tags` | list | Up to 15 tags. A row without details holds the tag that found the artist. |
| `similar_artists` | list | Up to 10 names |
| `bio_summary` | string or null | Summary of the biography, without the link at its end, cut to 600 characters |
| `entity_type` | string | Always `musician` |

---
[← Prev](harvest.md) · [Home](index.md)
