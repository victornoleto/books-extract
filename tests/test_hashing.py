import hashlib

from books_extract.hashing import sha256_of


def test_sha256_matches_hashlib(tmp_path):
    f = tmp_path / "x.bin"
    data = b"hello world\n" * 1000
    f.write_bytes(data)
    assert sha256_of(f) == hashlib.sha256(data).hexdigest()


def test_sha256_changes_with_content(tmp_path):
    a = tmp_path / "a.bin"
    a.write_bytes(b"aaaa")
    b = tmp_path / "b.bin"
    b.write_bytes(b"aaab")
    assert sha256_of(a) != sha256_of(b)


def test_sha256_stable_for_same_content(tmp_path):
    a = tmp_path / "a.bin"
    a.write_bytes(b"same content")
    b = tmp_path / "b.bin"
    b.write_bytes(b"same content")
    assert sha256_of(a) == sha256_of(b)
