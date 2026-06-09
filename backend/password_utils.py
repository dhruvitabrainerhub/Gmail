import base64
import hashlib
import os


def hash_password(password: str) -> str:
    """Hash password with scrypt (stdlib, no extra package)."""
    salt = os.urandom(16)
    key = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=32,
    )
    return "scrypt${salt}${key}".format(
        salt=base64.b64encode(salt).decode("ascii"),
        key=base64.b64encode(key).decode("ascii"),
    )


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algo, salt_b64, key_b64 = password_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(key_b64.encode("ascii"))
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=32,
        )
        return actual == expected
    except (ValueError, TypeError):
        return False
