"""Download the 19 core FJSPLib files to data/raw/fjsp and verify their SHA-256 checksums.

    python scripts/fetch_data.py
"""
from hmlv.data import fetch

if __name__ == "__main__":
    fetch()
