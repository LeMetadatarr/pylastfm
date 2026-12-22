# pylastfm
<!-- agent-hint
covers: what pylastfm is, how to install it and one first run
source: pylastfm/harvest/lastfm_artists.py, pyproject.toml
generated: no
verify: python ../.github/scripts/check_examples.py
see: docs/index.md
-->

pylastfm harvests artist records from the [Last.fm API](https://www.last.fm/api) into a JSONL file. It goes through a fixed list of music tags. It needs a [Last.fm API key](https://www.last.fm/api/account/create).

It is not a client for single queries. It has no call to search for or read one artist, album or track. The `pylastfm` package on PyPI is a different project, by another author: bindings for the API.

You are responsible for the terms of [Last.fm](https://www.last.fm/api/tos).

## Install

You need Python 3.11 or later. Install from a clone. Do not install `pylastfm` from PyPI: that is the other project.

```bash
git clone https://github.com/LeMetadatarr/pylastfm
cd pylastfm
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow .
```

Use harvestkit 0.1.3a1 or later. `pyproject.toml` also accepts older versions, and with those a second run of a completed harvest fails.

## Quickstart

Set your key, then run the harvester. This command stops after the first tag page that brings the file to 20 rows.

```bash
export LASTFM_API_KEY=your-key
pylastfm-harvest lastfm_artists --output data --limit 20
```

## Documentation

| Page | What you get there |
| :--- | :--- |
| [Documentation index](docs/index.md) | The reading order |
| [Run a harvest](docs/harvest.md) | Commands, options, rate limit, resume, errors and publication |
| [Dataset fields](docs/dataset.md) | The fields of each row |

## License

Apache-2.0
