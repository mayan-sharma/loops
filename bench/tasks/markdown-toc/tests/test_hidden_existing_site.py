from sitegen import build_page, build_site


def test_hidden_build_page_title_from_h1():
    page = build_page("# Hello & welcome\n\nhi", "index")
    assert "<title>Hello &amp; welcome</title>" in page
    assert "<p>hi</p>" in page


def test_hidden_build_page_fallback_title():
    assert "<title>notes</title>" in build_page("just text", "notes")


def test_hidden_build_site(tmp_path):
    src = tmp_path / "docs"
    (src / "guide").mkdir(parents=True)
    (src / "index.md").write_text("# Home\n", encoding="utf-8")
    (src / "guide" / "setup.md").write_text("Setup text\n", encoding="utf-8")
    (src / "image.png").write_bytes(b"\x89PNG")
    out = tmp_path / "site"
    written = build_site(src, out)
    assert written == [out / "guide" / "setup.html", out / "index.html"]
    setup = (out / "guide" / "setup.html").read_text(encoding="utf-8")
    assert 'href="../style.css"' in setup
    assert "<title>setup</title>" in setup
    assert not (out / "image.png").exists()
