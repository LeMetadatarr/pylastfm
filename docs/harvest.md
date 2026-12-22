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
| `-v` | off | Debug messages |

## What it reads

The harvester has a list of 155 tags: genres, moods and decades. For each tag it reads up to 20 pages of 50 top artists. For each artist that the file does not hold, it sends one more request for the details.

The file holds one row for each name, without regard to case, and one row for each MusicBrainz ID.

## Rate limit

The [API introduction](https://www.last.fm/api/intro) says that Last.fm can suspend an account that makes several calls per second without a stop. The default delay of 0.25 seconds permits 4 requests per second. Use `--delay 1` for a long run.

The harvester has a timeout of 20 seconds for each request. It honours the `HTTP_PROXY` and `HTTPS_PROXY` variables.

## Resume

The checkpoint `lastfm_artists_checkpoint.json` holds the tag and the page. Run the same command to continue. A run that stops while it writes a row can leave a file that the next run cannot continue.

After a complete harvest, a run fetches nothing and names the file to delete.

## Errors

A failed request does not stop the run. The log gets a warning.

| Failure | Result |
| :--- | :--- |
| Tag page: network error or HTTP error | The harvester skips the page and does not ask for it again |
| Artist details: network error or HTTP error | The row holds only the data of the tag list: `playcount` and `bio_summary` are `null` |
| HTTP 429 | It waits 30 seconds, then does the same as for an HTTP error |
| Tag page: HTTP 200 with an `error` field | It skips the tag, with no warning |
| Artist details: HTTP 200 with an `error` field | A row with `name` `null`, see [issue 8](https://github.com/LeMetadatarr/pylastfm/issues/8) |

So a harvest with a wrong key completes with no rows ([issue 5](https://github.com/LeMetadatarr/pylastfm/issues/5)). A run without a key also marks the harvest complete ([issue 6](https://github.com/LeMetadatarr/pylastfm/issues/6)). In the two cases, delete the checkpoint, correct the key and run again. Read the log after each run.

## Publish to Hugging Face

The `hf` extra installs the publisher of harvestkit. `--dry-run` builds the dataset and uploads nothing.

```bash
uv pip install --prerelease=allow ".[hf]"
python -m harvestkit.publish --name lastfm_artists --output data --dry-run
```

An upload needs `--license`. For a licence that has no Hugging Face ID, give its name and a link:

```bash
python -m harvestkit.publish --name lastfm_artists --output data --license other --license-name "Last.fm API terms of service" --license-link https://www.last.fm/api/tos --source-name Last.fm --source-url https://www.last.fm
```

The command uploads a private dataset to `LeData/media-metadata-lastfm-artists`.

---
[← Prev](index.md) · [Home](index.md) · [Next →](dataset.md)
