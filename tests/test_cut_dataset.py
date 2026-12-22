"""A dataset cut inside a UTF-8 letter does not stop the name scan, which runs
before the engine can repair the file."""
from harvestkit.engine import Source

from pylastfm.harvest.lastfm_artists import LastfmArtistsSource


def test_run_reads_past_a_cut_letter(monkeypatch, tmp_path):
    monkeypatch.setattr(Source, "run", lambda self, output_dir=None, limit=0: 0)
    line = '{"name": "Björk"}\n{"name": "Mot'.encode() + "ö".encode()[:1]
    (tmp_path / "lastfm_artists.jsonl").write_bytes(line)
    source = LastfmArtistsSource(delay=0)
    source.run(tmp_path)
    assert source._seen_names == {"björk"}
