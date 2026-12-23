"""A failed Last.fm request keeps the API key off the wire and out of the log."""
import logging
import traceback

import pytest
import requests

from pylastfm.harvest.lastfm_artists import LastfmArtistsSource, LastfmError

KEY = "DUMMYSECRET123"


@pytest.mark.parametrize("value", [KEY, KEY + " ", KEY + "\n", " " + KEY, KEY + "/+ x"])
@pytest.mark.parametrize("status", [403, None])
def test_key_is_sent_over_https_and_not_logged(monkeypatch, caplog, status, value):
    sent = []

    def send(self, request, **kwargs):
        sent.append(request.url)
        if status is None:
            raise requests.ConnectionError(f"Max retries exceeded with url: {request.url}")
        response = requests.Response()
        response.status_code, response.url = status, request.url
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    monkeypatch.setenv("LASTFM_API_KEY", value)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    source = LastfmArtistsSource(delay=0)
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(LastfmError) as info:
            source._api("tag.gettopartists", tag="rock")
    assert sent[0].startswith("https://")
    assert "tag.gettopartists" in caplog.text
    assert KEY not in caplog.text + "".join(traceback.format_exception(info.value))
    assert ("api_key=***" in caplog.text) == (status is None)
