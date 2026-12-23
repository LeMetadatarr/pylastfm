"""The debug lines of urllib3 do not hold the Last.fm key. The server is on this machine."""
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests
from requests.adapters import HTTPAdapter

from pylastfm.harvest.lastfm_artists import LastfmArtistsSource, LastfmError


class _Answer(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.server.body)))
        self.end_headers()
        self.wfile.write(self.server.body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    http = HTTPServer(("127.0.0.1", 0), _Answer)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http
    http.shutdown()
    http.server_close()


@pytest.fixture
def source(monkeypatch, caplog):
    monkeypatch.setenv("LASTFM_API_KEY", "DUMMY key/+9")
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    caplog.set_level(logging.DEBUG)
    src = LastfmArtistsSource(delay=0)
    src.session().trust_env = False
    return src


def test_the_request_line_does_not_hold_the_key(server, source, caplog):
    server.body = b'{"tag": {}}'
    source.base = f"http://127.0.0.1:{server.server_port}/2.0/"
    assert source._api("tag.getinfo", tag="rock") == {"tag": {}}
    assert "DUMMY" not in caplog.text and "%2F%2B9" not in caplog.text
    assert '"GET /2.0/?method=tag.getinfo&api_key=***&format=json&tag=rock HTTP/1.1" 200' in caplog.text


def test_the_retry_line_does_not_hold_the_key(source, caplog):
    source.session().mount("http://", HTTPAdapter(max_retries=1))
    source.base = "http://127.0.0.1:1/2.0/"
    with pytest.raises(LastfmError):
        source._api("tag.getinfo", tag="rock")
    assert "Retrying" in caplog.text and "DUMMY" not in caplog.text


def test_the_line_of_another_request_does_not_change(server, source, caplog):
    server.body = b"{}"
    requests.get(f"http://127.0.0.1:{server.server_port}/x?api_key=mine")
    assert '"GET /x?api_key=mine HTTP/1.1" 200' in caplog.text


@pytest.mark.parametrize("name", ["urllib3.connectionpool", "urllib3.util.retry"])
def test_a_log_call_with_wrong_arguments_does_not_raise(name, monkeypatch, caplog):
    monkeypatch.setattr(logging, "raiseExceptions", False)
    logger = logging.getLogger(name)
    monkeypatch.setattr(logger, "handlers", [logging.StreamHandler()])
    monkeypatch.setattr(logger, "propagate", False)
    with caplog.at_level(logging.DEBUG, name):
        logger.debug("%d and %d", "one")
