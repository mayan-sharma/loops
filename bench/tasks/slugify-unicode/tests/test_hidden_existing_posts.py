import datetime as dt

from blogkit import Post, new_post, unique_slug


def test_hidden_unique_slug_free():
    assert unique_slug("Release notes", set()) == "release-notes"


def test_hidden_unique_slug_taken():
    taken = {"release-notes", "release-notes-2"}
    assert unique_slug("Release notes", taken) == "release-notes-3"


def test_hidden_new_post_and_permalink():
    post = new_post("Release notes", dt.date(2026, 3, 9), taken=["release-notes"])
    assert post == Post("Release notes", dt.date(2026, 3, 9), "release-notes-2")
    assert post.permalink == "/2026/03/release-notes-2/"
