import pytest

from minivcs import BlobStore, blob_id


def test_hidden_put_get_roundtrip(tmp_path):
    store = BlobStore(tmp_path)
    oid = store.put("hello\n")
    assert oid == blob_id("hello\n")
    assert store.get(oid) == "hello\n"
    assert oid in store


def test_hidden_blob_id_is_sha1_hex():
    assert blob_id("") == "da39a3ee5e6b4b0d3255bfef95601890afd80709"


def test_hidden_layout_on_disk(tmp_path):
    store = BlobStore(tmp_path)
    oid = store.put("x")
    assert (tmp_path / "objects" / oid[:2] / oid[2:]).read_bytes() == b"x"


def test_hidden_put_is_idempotent_and_ids_sorted(tmp_path):
    store = BlobStore(tmp_path)
    ids = {store.put(t) for t in ["a", "b", "a", "c"]}
    assert len(ids) == 3
    assert store.ids() == sorted(ids)


def test_hidden_missing_blob(tmp_path):
    store = BlobStore(tmp_path)
    missing = blob_id("never stored")
    assert missing not in store
    with pytest.raises(KeyError):
        store.get(missing)


def test_hidden_bad_id(tmp_path):
    store = BlobStore(tmp_path)
    assert "nope" not in store
    with pytest.raises(ValueError):
        store.get("../../etc/passwd")


def test_hidden_unicode_text(tmp_path):
    store = BlobStore(tmp_path)
    oid = store.put("crème brûlée\n")
    assert store.get(oid) == "crème brûlée\n"
