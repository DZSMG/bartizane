from urllib.error import HTTPError

import pytest

from ci.release import PAGES, PDF, manifest, probe


@pytest.fixture
def site(tmp_path):
    for name in PAGES | PDF | {"assets/demo.css", "data/demo.json"}:
        for base in (tmp_path, tmp_path / "_site"):
            p = base / name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_bytes(b"sample\r\n")
    return tmp_path


@pytest.mark.parametrize(
    "name",
    [
        "en/dashboard.html",
        "downloads/Bartizane-zh.pdf",
        "data/unreviewed.json",
        "assets/demo.css",
    ],
)
def test_reject_output(site, name):
    path = site / "_site" / name
    if name.endswith(".html"):
        path.unlink()
    else:
        path.write_bytes(b"bad")
    with pytest.raises(ValueError, match=name):
        manifest(site, "sha", "run")


def test_probe(site):
    info = manifest(site, "sha", "run")

    def read(url):
        return b"sample\n" if url.endswith(".html") else b"sample\r\n"

    probe(info, "https://example.org/demo", "sha", "run", read)
    with pytest.raises(ValueError):
        probe(info, "https://example.org/demo", "old", "run", read)
    for case in ["404", "old"]:

        def broken(url, case=case):
            if url.endswith("zh/index.html") and case == "404":
                raise HTTPError(url, 404, "missing", {}, None)
            if url.endswith("demo.css") and case == "old":
                return b"sample\n"
            return read(url)

        waits = []
        with pytest.raises(
            RuntimeError, match="zh/index.html" if case == "404" else "demo.css"
        ):
            probe(info, "https://example.org/demo", "sha", "run", broken, waits.append)
        assert waits == [30, 30]
