"""Failed and error answers, a missing key and a cut dataset, with no network."""
import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from pylastfm.harvest import lastfm_artists as lf

OK = (200, {"topartists": {"artist": [{"name": "Björk"}], "@attr": {"totalPages": 1}}})
INFO = (200, {"artist": {"name": "Björk", "mbid": "m1", "stats": {"playcount": "7"}}})


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("LASTFM_API_KEY", "dummy")
    monkeypatch.setattr(lf, "TAGS", ["rock", "pop"])
    monkeypatch.setattr("time.sleep", lambda seconds: None)


def answer(monkeypatch, tags=(OK,), info=(INFO,)):
    """Serve the two methods; the last reply of a list repeats."""
    queues = {"tag.gettopartists": list(tags), "artist.getinfo": list(info)}
    asked = []

    def send(self, request, **kwargs):
        query = parse_qs(urlsplit(request.url).query)
        asked.append(query)
        queue = queues[query["method"][0]]
        status, body = queue.pop(0) if len(queue) > 1 else queue[0]
        response = requests.Response()
        response.status_code, response.url = status, request.url
        response.raw = io.BytesIO(json.dumps(body).encode())
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    return asked


def run(path):
    return lf.LastfmArtistsSource(delay=0).run(path)


def rows(path):
    text = (path / "lastfm_artists.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


@pytest.mark.parametrize("reply", [
    (403, {"error": 10, "message": "Invalid API key"}), (429, {}),
    (200, {"error": 10}), (200, {"error": 29}), (503, {}),
])
def test_a_failed_tag_page_stops_the_run_and_is_asked_again(monkeypatch, tmp_path, reply):
    answer(monkeypatch, tags=[reply])
    with pytest.raises(lf.LastfmError):
        run(tmp_path)
    assert not (tmp_path / "lastfm_artists.jsonl").exists()
    asked = answer(monkeypatch)
    assert run(tmp_path) == 1
    assert (asked[0]["tag"], asked[0]["page"]) == (["rock"], ["1"])


def test_a_temporary_failure_is_repeated(monkeypatch, tmp_path):
    answer(monkeypatch, tags=[(503, {}), (200, {"error": 16}), OK])
    assert run(tmp_path) == 1


def test_no_key_saves_no_row(monkeypatch, tmp_path):
    monkeypatch.delenv("LASTFM_API_KEY")
    with pytest.raises(lf.LastfmError, match="LASTFM_API_KEY"):
        run(tmp_path)
    assert not (tmp_path / "lastfm_artists.jsonl").exists()
    manifest = json.loads((tmp_path / "lastfm_artists_manifest.json").read_text())
    assert manifest["state"] == "partial"
    monkeypatch.setenv("LASTFM_API_KEY", "dummy")
    answer(monkeypatch)
    assert run(tmp_path) == 1


@pytest.mark.parametrize("code", [6, 8])
def test_an_error_answer_of_getinfo_gives_the_row_of_the_list(monkeypatch, tmp_path, code):
    answer(monkeypatch, info=[(200, {"error": code, "message": "no"})])
    assert run(tmp_path) == 1
    assert rows(tmp_path)[0]["name"] == "Björk"


@pytest.mark.parametrize("reply", [(429, {}), (200, {"error": 26})])
def test_a_refused_getinfo_saves_no_row(monkeypatch, tmp_path, reply):
    answer(monkeypatch, info=[reply])
    with pytest.raises(lf.LastfmError):
        run(tmp_path)
    assert not (tmp_path / "lastfm_artists.jsonl").exists()


@pytest.mark.parametrize("cut", [1, 12])
def test_a_cut_last_line_resumes_and_is_fetched_again(monkeypatch, tmp_path, cut):
    whole = '{"mbid": "a", "name": "Abba"}\n'.encode()
    line = '{"name": "Björk"}'.encode()
    line = line[:line.index("ö".encode()) + 1] if cut == 1 else line[:cut]
    (tmp_path / "lastfm_artists.jsonl").write_bytes(whole + line)
    answer(monkeypatch)
    assert run(tmp_path) == 2
    assert [r["name"] for r in rows(tmp_path)] == ["Abba", "Björk"]


def top(*names, pages=1):
    return (200, {"topartists": {"artist": [{"name": n} for n in names],
                                 "@attr": {"totalPages": pages}}})


@pytest.mark.parametrize("artist", [{}, {"name": None}, {"name": ""}])
def test_no_such_artist_is_a_logged_skip(monkeypatch, tmp_path, caplog, artist):
    answer(monkeypatch, info=[(200, {"artist": artist})])
    assert run(tmp_path) == 0
    assert "no artist 'Björk'" in caplog.text


def test_an_answer_without_the_artist_raises(monkeypatch, tmp_path):
    answer(monkeypatch, info=[(200, {})])
    with pytest.raises(lf.LastfmError, match="no artist field"):
        run(tmp_path)
    assert not (tmp_path / "lastfm_artists.jsonl").exists()


def test_one_object_is_a_list_of_one(monkeypatch, tmp_path):
    one = (200, {"topartists": {"artist": {"name": "Björk"}, "@attr": {"totalPages": 1}}})
    info = (200, {"artist": {"name": "Björk", "tags": {"tag": {"name": "pop"}},
                             "similar": {"artist": {"name": "Sugarcubes"}}}})
    answer(monkeypatch, tags=[one], info=[info])
    assert run(tmp_path) == 1
    assert (rows(tmp_path)[0]["tags"], rows(tmp_path)[0]["similar_artists"]) == (
        ["pop"], ["Sugarcubes"])


@pytest.mark.parametrize("reply", [(200, {"error": 6}), (500, {}), (500, {"error": 6})])
def test_a_refused_tag_is_skipped_and_named(monkeypatch, tmp_path, caplog, reply):
    monkeypatch.setattr(lf, "ATTEMPTS", 2)
    answer(monkeypatch, tags=[reply] * (1 if reply[1].get("error") else 2) + [OK])
    assert run(tmp_path) == 1
    assert "skipped tags: rock (page 1)" in caplog.text


def test_a_skipped_tag_is_named_after_a_resume(monkeypatch, tmp_path, caplog):
    answer(monkeypatch, tags=[(200, {"error": 6}), top("Björk", pages=2), (503, {})])
    with pytest.raises(lf.LastfmError):
        run(tmp_path)
    caplog.clear()
    answer(monkeypatch)
    assert run(tmp_path) == 1
    assert "skipped tags: rock (page 1)" in caplog.text


@pytest.mark.parametrize("reply", [(502, {}), (503, {}), (200, {"error": 8}),
                                   (500, {"error": 16})])
def test_a_temporary_fault_of_a_tag_stops_the_run(monkeypatch, tmp_path, reply):
    answer(monkeypatch, tags=[reply])
    with pytest.raises(lf.LastfmError):
        run(tmp_path)
    assert not (tmp_path / "lastfm_artists.jsonl").exists()


@pytest.mark.parametrize("body", [{}, {"topartists": {}}, {"topartists": None}])
def test_a_tag_answer_without_the_list_raises(monkeypatch, tmp_path, body):
    answer(monkeypatch, tags=[(200, body)])
    with pytest.raises(lf.LastfmError, match="no artist list"):
        run(tmp_path)
    assert not (tmp_path / "lastfm_artists.jsonl").exists()


@pytest.mark.parametrize("second", ["Bjork", "Björk"])
def test_a_renamed_artist_is_written_once_after_a_stop(monkeypatch, tmp_path, second):
    renamed = (200, {"artist": {"name": "Björk"}})
    answer(monkeypatch, tags=[top("Bjork"), (503, {})], info=[renamed])
    with pytest.raises(lf.LastfmError):
        run(tmp_path)
    asked = answer(monkeypatch, tags=[top(second)], info=[renamed])
    assert run(tmp_path) == 1
    assert [(r["name"], r["requested_name"]) for r in rows(tmp_path)] == [("Björk", "Bjork")]
    assert not [q for q in asked if q["method"] == ["artist.getinfo"]]


def test_two_names_of_one_artist_give_one_row(monkeypatch, tmp_path):
    answer(monkeypatch, tags=[top("Bjork", "Bjork Gudmundsdottir"), top()],
           info=[(200, {"artist": {"name": "Björk"}})])
    assert run(tmp_path) == 1


@pytest.mark.parametrize("reply", [(200, {"error": 6}), (500, {}), (404, {})])
def test_three_refused_tags_in_a_row_raise_and_are_asked_again(monkeypatch, tmp_path, reply):
    monkeypatch.setattr(lf, "TAGS", ["rock", "pop", "jazz", "folk"])
    monkeypatch.setattr(lf, "ATTEMPTS", 1)
    answer(monkeypatch, tags=[reply])
    with pytest.raises(lf.LastfmError, match="3 tags in a row.*rock.*pop.*jazz"):
        run(tmp_path)
    assert not (tmp_path / "lastfm_artists.jsonl").exists()
    asked = answer(monkeypatch)
    assert run(tmp_path) == 1
    assert asked[0]["tag"] == ["rock"]


def test_an_empty_page_before_the_last_names_its_tag(monkeypatch, tmp_path, caplog):
    answer(monkeypatch, tags=[top("Björk", pages=3), top(pages=3), top()])
    assert run(tmp_path) == 1
    assert "skipped tags: rock (page 2)" in caplog.text


def test_a_repeated_tag_is_asked_once(monkeypatch, tmp_path):
    monkeypatch.setattr(lf, "TAGS", ["rock", "pop", "rock", "jazz", "pop"])
    asked = answer(monkeypatch)
    run(tmp_path)
    assert [q["tag"][0] for q in asked if "tag" in q] == ["rock", "pop", "jazz"]


def test_an_old_checkpoint_on_a_repeated_tag_continues_at_the_next_tag(monkeypatch):
    monkeypatch.setattr(lf, "TAGS", ["rock", "pop", "rock", "jazz"])
    asked = answer(monkeypatch)
    source = lf.LastfmArtistsSource(delay=0)
    assert source.fetch({"tag_idx": 2, "tag_page": 3})[1] is None
    assert [(q["tag"], q["page"]) for q in asked if "tag" in q] == [(["jazz"], ["1"])]
