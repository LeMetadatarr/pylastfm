# Run a harvest
<!-- agent-hint
covers: the lastfm_artists harvester, key, options, tags, rate limit, resume, errors, publication
source: pylastfm/harvest/__init__.py:main, pylastfm/harvest/lastfm_artists.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: dataset.md
-->

`lastfm_artists` runs on [harvestkit](https://github.com/LeMetadatarr/harvestkit).

## Key

Get a key on the [API account page](https://www.last.fm/api/account/create), and set it in the variable `LASTFM_API_KEY`. The harvester removes spaces and line ends around the key. It sends the key over https, and writes `***` for the key in its log.

## Example

This call reads page 1 of the first tag, `rock`. The answer below is made up.

```python
import os

from pylastfm.harvest.lastfm_artists import LastfmArtistsSource

os.environ.setdefault("LASTFM_API_KEY", "your-key")
source = LastfmArtistsSource()
rows, cursor = source.fetch(source.initial_cursor())
print(rows[0]["name"], rows[0]["listeners"], rows[0]["tags"])
print(cursor)
```

```text
Example Band 120 ['rock']
{'tag_idx': 0, 'tag_page': 2}
```

## Command

```bash
pylastfm-harvest --list
```

```bash
pylastfm-harvest lastfm_artists --output data --limit 20
```

| Option | Default | Effect |
| :--- | :--- | :--- |
| `--output DIR` | `~/.cache/metadatarr/scrapers` | Folder of the data file and the checkpoint |
| `--delay SECS` | `0.25` | Minimum time between requests |
| `--limit N` | `0` (no limit) | Stop after the tag page that brings the file to `N` rows |
| `--accept-gap` | off | Go on when the data file lost rows, see [Resume](#resume) |
| `-v` | off | Debug messages |

## What it reads

The harvester has a list of 155 tags: genres, moods and decades. It uses the methods `tag.getTopArtists` and `artist.getInfo`. For each tag it reads up to 20 pages of 50 top artists. For each artist that the file does not hold, it sends one more request for the details.

The file holds one row for each name, without regard to case, and one row for each MusicBrainz ID.

## Rate limit

The [API introduction](https://www.last.fm/api/intro) says that Last.fm can suspend an account that makes several calls per second without a stop. The default delay of 0.25 seconds permits 4 requests per second. Use `--delay 1` for a long run.

The harvester has a timeout of 20 seconds for each request. It honours the `HTTP_PROXY` and `HTTPS_PROXY` variables.

## Resume

The checkpoint `lastfm_artists_checkpoint.json` holds the tag and the page. Run the same command to continue. When a run stopped while it wrote a row, the next run removes the cut line and fetches that artist again.

With harvestkit 0.1.4a1 or later, a run stops with an error when the data file holds less than the checkpoint records. `--accept-gap` goes on with the gap.

After a complete harvest, a run fetches nothing and names the file to delete.

## Errors

A temporary failure of a request is repeated, up to 3 attempts, with 30 seconds between them for a rate limit. A run that stops with an error does not mark the harvest complete. Read the log after each run.

| Failure | Result |
| :--- | :--- |
| No key | The run stops with an error before a request |
| Refused key, or a rate limit that lasts | The run stops with an error |
| Tag page: temporary fault, such as a network error, or an answer without the list | The run stops with an error. The next run asks for the page again |
| Tag page: refused, such as API error 6 or HTTP 500 | The tag is skipped and named at the end |
| Three refused tags in a row | The run stops with an error. The checkpoint does not pass them, so the next run asks for them again |
| Tag page: empty page before the last one | The tag is named with the skipped tags |
| Artist details: another failure | The row holds only the data of the tag list: `playcount` and `bio_summary` are `null` |
| Artist details: the answer has no `artist` field | The run stops with an error |
| Artist details: the answer has no artist | The artist is skipped, with a warning |

## Publish to Hugging Face

The `hf` extra installs the packages that the publisher of harvestkit needs. `--dry-run` builds the dataset and uploads nothing.

```bash
uv pip install --prerelease=allow ".[hf]"
python -m harvestkit.publish --name lastfm_artists --output data --dry-run
```

An upload needs `--license`. The data label is CC BY-NC-SA 4.0. It is a label for the data, not for the code:

```bash
python -m harvestkit.publish --name lastfm_artists --output data --license cc-by-nc-sa-4.0 --source-name Last.fm --source-url https://www.last.fm
```

The command uploads a private dataset to `LeData/media-metadata-lastfm-artists`.

---
[← Prev](index.md) · [Home](index.md) · [Next →](dataset.md)
