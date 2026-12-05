"""Pin the original bookstore's blocking script for the loopback snapshot."""
from hashlib import sha256
from pathlib import Path

REMOTE = "https://ajax.googleapis.com/ajax/libs/jquery/1.9.1/jquery.min.js"
ORIGINAL_SRC = b'src="http://ajax.googleapis.com/ajax/libs/jquery/1.9.1/jquery.min.js"'
RELATIVE = "vendor/jquery-1.9.1.min.js"
LOCAL_SRC = f'src="/book-snapshot/{RELATIVE}"'.encode("ascii")
DIGEST = "c12f6098e641aaca96c60215800f18f5671039aecf812217fab3c0d152f6adb4"


def pinned(root: Path) -> bool:
    path = root / RELATIVE
    if not path.is_file():
        return False  # Older snapshots can still use their original URL.
    if sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError(f"Invalid jQuery digest in {path}; refresh the snapshot")
    return True
