"""One password for the app, every run and every result file. The password itself is never written down.

Files are locked with AES-256-GCM in pieces, so a large file never has to fit in memory and a cut or swapped piece
is refused. The key comes from the password by PBKDF2-SHA256, which a browser can also do, so the viewer unlocks
files on its own page and sends nothing anywhere.
"""

import hashlib
import hmac
import json
import os
import struct
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from blockwork_scnd.contract import ContractError

MAGIC = b"SCNDLOCK1\n"
ROUNDS = 600_000
PIECE = 8 * 1024 * 1024
SHORTEST = 12


def key_from(password: str, salt: bytes, rounds: int = ROUNDS) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds, 32)


def check_strength(password: str) -> str | None:
    if len(password) < SHORTEST:
        return f"Use at least {SHORTEST} characters. Four random words work well."
    if len(set(password)) < 6:
        return "Use a password with more variety."
    return None


class Gate:
    """Checks the password for the app. It keeps a salted check value, readable only by this user."""

    def __init__(self, path: Path):
        self.path = Path(path)

    @property
    def is_set(self) -> bool:
        return self.path.exists()

    def set(self, password: str) -> None:
        weak = check_strength(password)
        if weak:
            raise ContractError(weak)
        salt = os.urandom(16)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps({"salt": salt.hex(), "rounds": ROUNDS, "check": hashlib.sha256(b"gate" + key_from(password, salt)).hexdigest()})
        handle = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(handle, "w") as out:
            out.write(body)

    def opens(self, password: str) -> bool:
        if not self.is_set:
            return False
        held = json.loads(self.path.read_text())
        mine = hashlib.sha256(b"gate" + key_from(password, bytes.fromhex(held["salt"]), held["rounds"])).hexdigest()
        return hmac.compare_digest(mine, held["check"])


def lock(source: Path, target: Path, password: str) -> None:
    """Layout: magic, salt (16), rounds (4), then pieces of [last? (1), length (4), nonce (12), locked bytes]."""
    salt = os.urandom(16)
    box, header = AESGCM(key_from(password, salt)), MAGIC + salt + struct.pack(">I", ROUNDS)
    with open(source, "rb") as src, open(target, "wb") as out:
        out.write(header)
        number, piece = 0, src.read(PIECE)
        while True:
            after = src.read(PIECE)
            last = not after
            nonce = os.urandom(12)
            sealed = box.encrypt(nonce, piece, header + struct.pack(">I?", number, last))
            out.write(struct.pack(">?I", last, len(sealed)) + nonce + sealed)
            if last:
                break
            number, piece = number + 1, after


def unlock(source: Path, target: Path, password: str) -> None:
    with open(source, "rb") as src, open(target, "wb") as out:
        header = src.read(len(MAGIC) + 20)
        if not header.startswith(MAGIC) or len(header) != len(MAGIC) + 20:
            raise ContractError("This is no locked result file.")
        rounds = struct.unpack(">I", header[-4:])[0]
        if not 100_000 <= rounds <= 10_000_000:
            raise ContractError("This is no locked result file.")
        box = AESGCM(key_from(password, header[len(MAGIC):-4], rounds))
        number, last = 0, False
        while not last:
            head = src.read(17)
            if len(head) != 17:
                raise ContractError("This file is cut short. Download it again.")
            last, size = struct.unpack(">?I", head[:5])
            try:
                out.write(box.decrypt(head[5:], src.read(size), header + struct.pack(">I?", number, last)))
            except InvalidTag:
                raise ContractError("Wrong password, or the file was changed.") from None
            number += 1
        if src.read(1):
            raise ContractError("This file has extra data at its end, so it was changed.")
