# AGENTS.md

pylastfm is a harvestkit source for Last.fm artists.

| Path | Content |
| :--- | :--- |
| `pylastfm/harvest/lastfm_artists.py` | tags, requests and row mapping |
| `pylastfm/harvest/__init__.py` | the `pylastfm-harvest` command |
| `docs/` | user documentation and the made-up response fixture |

## Commands

```bash
uv venv
source .venv/bin/activate
uv pip install --prerelease=allow -e ".[test]"
pytest tests/ -q
git clone https://github.com/LeMetadatarr/.github ../.github  # once
python ../.github/scripts/check_examples.py
```

The checker runs the Python examples of the README and the docs against `docs/fixtures/responses.json`, without network.

## Rules

- Do not edit `version.py`.
- Do not send test requests to Last.fm. Add a made-up fixture.
- Do not put a real key in a file or a log.
- Do not reorder `TAGS`: a checkpoint holds the index of a tag.
- Do not install or publish the PyPI name `pylastfm`. It belongs to another project.
- When you change a row field, change `docs/dataset.md`.
