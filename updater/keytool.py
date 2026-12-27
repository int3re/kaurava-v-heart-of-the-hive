"""Publisher only. Keep the signing key out of the checkout and client."""
from pathlib import Path
import os
import win32crypt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

KEY = Path(os.environ["LOCALAPPDATA"]) / "KauravaV-Publisher" / "feed.key.dpapi"


def private_key():
    return Ed25519PrivateKey.from_private_bytes(
        win32crypt.CryptUnprotectData(KEY.read_bytes(), None, None, None, 1)[1])


if __name__ == "__main__":
    if not KEY.exists():
        KEY.parent.mkdir(exist_ok=True, parents=True)
        sealed = win32crypt.CryptProtectData(Ed25519PrivateKey.generate().private_bytes_raw(),
                                              "Kaurava V preview", None, None, None, 1)
        with KEY.open("xb") as output:
            output.write(sealed)
    print(private_key().public_key().public_bytes_raw().hex())
