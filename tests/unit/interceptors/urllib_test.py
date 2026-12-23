import io
import shutil
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.client import HTTPResponse

import pytest

import pook
from tests.unit.interceptors.base import StandardTests


class TestUrllib(StandardTests):
    def make_request(self, method, url, content=None, headers=None):
        req_headers = {}
        if headers:
            for header, value in headers:
                if header in req_headers:
                    req_headers[header] += f", {value}"
                else:
                    req_headers[header] = value

        request = Request(
            url=url,
            method=method,
            data=content,
            headers=req_headers,
        )
        try:
            response: HTTPResponse = urlopen(request)
            return response.status, response.read(), response.headers
        except HTTPError as e:
            return e.code, e.msg


@pytest.mark.pook
def test_urllib_ssl():
    pook.get("https://example.com").reply(200).body("Hello from pook")
    res = urlopen("https://example.com")

    assert res.read() == b"Hello from pook"
    assert res.version == 11
    assert res.length == 15
    assert res.headers.get("Content-Length") == "15"


@pytest.mark.pook
def test_urllib_clear():
    pook.get("http://example.com").reply(200).body("Hello from pook")
    res = urlopen("http://example.com")

    assert res.read() == b"Hello from pook"
    assert res.version == 11
    assert res.length == 15
    assert res.headers.get("Content-Length") == "15"


@pytest.mark.pook
def test_without_body_response_length_is_zero():
    pook.get("http://example.com").reply(200)
    res = urlopen("http://example.com")

    assert res.read() == b""
    assert res.version == 11
    assert res.length == 0
    assert res.headers.get("Content-Length") == "0"


@pytest.mark.pook
def test_content_length_set_by_mock_is_kept():
    # A HEAD reply announces the size of a body it does not send.
    pook.head("http://example.com").reply(200).header("Content-Length", "100")
    res = urlopen(Request("http://example.com", method="HEAD"))

    assert res.headers.get_all("Content-Length") == ["100"]


@pytest.mark.pook
def test_chunked_response_has_no_content_length():
    pook.get("http://example.com").reply(200).body("Hello from pook", chunked=True)
    res = urlopen("http://example.com")

    assert res.headers.get("Transfer-Encoding") == "chunked"
    assert "Content-Length" not in res.headers


@pytest.mark.pook
def test_response_read_in_parts():
    pook.get("http://example.com").reply(200).body("Hello from pook")
    res = urlopen("http://example.com")

    assert res.read(5) == b"Hello"
    assert res.read1(5) == b" from"
    assert res.read() == b" pook"
    assert res.read() == b""


@pytest.mark.pook
def test_response_copied_to_file():
    pook.get("http://example.com").reply(200).body("Hello from pook")
    out = io.BytesIO()

    shutil.copyfileobj(urlopen("http://example.com"), out)

    assert out.getvalue() == b"Hello from pook"


@pytest.mark.pook
def test_response_read_by_line():
    pook.get("http://example.com").times(2).reply(200).body("one\ntwo\n")

    assert list(urlopen("http://example.com")) == [b"one\n", b"two\n"]

    text = io.TextIOWrapper(urlopen("http://example.com"), encoding="utf-8")
    assert text.read() == "one\ntwo\n"


@pytest.mark.pook
def test_error_response_read_in_parts():
    pook.get("http://example.com").reply(404).body("Not found")

    with pytest.raises(HTTPError) as exc_info:
        urlopen("http://example.com")

    assert exc_info.value.read(3) == b"Not"
    assert exc_info.value.read() == b" found"


@pytest.mark.pook
def test_response_body_from_list():
    pook.get("http://example.com").reply(200).body(["Hello ", "from pook"])
    res = urlopen("http://example.com")

    assert res.length == 15
    assert res.read() == b"Hello from pook"
