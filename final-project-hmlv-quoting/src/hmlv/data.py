"""Core FJSPLib instances (Brandimarte mk01-mk15, Kacem 1-4): location and download.
Files are fetched from a pinned commit and checked against SHA-256; see data/SOURCES.md."""
import hashlib
import os
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("HMLV_DATA", PROJECT / "data" / "raw" / "fjsp"))
RESULTS = PROJECT / "results"

REPO = "https://github.com/scheduleopt/benchmarks"
COMMIT = "65cddc9ca61329b0fba5fa25bb13d919ceb15277"
PREFIX = "flexible-jobshop/instances/fjsp"

SHA256 = {
    "Brandimarte1993/mk01.txt": "d41e39a41d218ec19f5e9fb83a5a0bdc76dcfb93fa38a0d565318b3795c7d9fa",
    "Brandimarte1993/mk02.txt": "44360812291e71cb7f891a21495eecfa281b3f196940cd13d5f6c2a528679ad2",
    "Brandimarte1993/mk03.txt": "ede843eb1a261ebbeef09265d4de6adcf578b369d1af04cc779f91afbf73cd92",
    "Brandimarte1993/mk04.txt": "b751cfef26d2b4a2af392107e69a9272eb3eebbd960592ed6557a1166a8670ee",
    "Brandimarte1993/mk05.txt": "5b02c162a32a2089736310842d63ca84a14c6b2c471581d425e54f0edde0aa74",
    "Brandimarte1993/mk06.txt": "a9978b79a4d3b22e7eb6721f64a9b08a3e9ee0f24a7dfbbf874fa021cf6049d1",
    "Brandimarte1993/mk07.txt": "77f883325b0cde6b1349a015c6dccdbb2d80c41d6452e56d1bc148587a3c7e7a",
    "Brandimarte1993/mk08.txt": "d06776e82c0fe7b00a705bda06759ad4668025fefd1125f6639fd62d9a8bbf18",
    "Brandimarte1993/mk09.txt": "93a7f6dc3ff60d87b88511f7f0a73ce7116f9e1399822176bb8bd0adf51b80eb",
    "Brandimarte1993/mk10.txt": "f926d3522a57571182799de36be8d883f2b9996740a7a05292687edcab6d6d06",
    "Brandimarte1993/mk11.txt": "f1f02c236aa2db35fb9c4841f3367dc8b5c3be560f4abbcd50ac00c08e3aea89",
    "Brandimarte1993/mk12.txt": "4cd974c0d63caf0c07c55996ce6833e4c424a7eb5c52163d0497b497dbff43b2",
    "Brandimarte1993/mk13.txt": "43a9feab27578eae73846cd79682cc4960664b1fdd070f4275d538db5f153702",
    "Brandimarte1993/mk14.txt": "82117f847c16ca93edaad40075f0ebacbbad2d3daa8c8a084e6800dd4a8b0d9e",
    "Brandimarte1993/mk15.txt": "f0e124f5ffb8b702268e0010e596021a37d3d976f29bfde20271ed9acad83ded",
    "KacemHammadiBorne2002/kacem1.txt": "e7ac0416c62edda928ff61d7f116246de7f3048552489c20e2a5c63a3c27e27c",
    "KacemHammadiBorne2002/kacem2.txt": "a209a486173c3043420c9237dea6e1709d1987205269a0d23c617937742de3a8",
    "KacemHammadiBorne2002/kacem3.txt": "bf695b7be877b42948a1036b895779c4eeabee34508b5f716328b5708ae83013",
    "KacemHammadiBorne2002/kacem4.txt": "1882d27c3e61e2b714faaf80434ddeb31aa56073d47095d5f3c40a8f43fdc447",
}


def rel(path):
    """Path relative to the project folder, for messages."""
    try:
        return Path(path).resolve().relative_to(PROJECT)
    except ValueError:
        return Path(path)


def _ok(path, digest):
    return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest


def core_paths(names=None, data_dir=None):
    """Paths of the core instances in study order; `names` (e.g. ["mk01", "kacem1"]) selects a subset."""
    d = Path(data_dir or DATA_DIR)
    rels = [r for r in SHA256 if names is None or Path(r).stem in names]
    missing = [r for r in rels if not (d / r).exists()]
    if missing:
        raise FileNotFoundError(f"{len(missing)} instance files missing under {d}; run hmlv.data.fetch()")
    return [d / r for r in rels]


def fetch(data_dir=None, verbose=True):
    """Download the 19 core files (raw GitHub at the pinned commit, git as fallback) and verify them."""
    d = Path(data_dir or DATA_DIR)
    todo = [r for r, h in SHA256.items() if not _ok(d / r, h)]
    for f in list(todo):
        url = f"https://raw.githubusercontent.com/scheduleopt/benchmarks/{COMMIT}/{PREFIX}/{f}"
        try:
            (d / f).parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url, timeout=30) as r:
                (d / f).write_bytes(r.read())
            if _ok(d / f, SHA256[f]):
                todo.remove(f)
        except OSError:
            break
    if todo:
        _fetch_git(d, todo)
    bad = [r for r, h in SHA256.items() if not _ok(d / r, h)]
    if bad:
        raise RuntimeError(f"checksum mismatch or missing: {bad}")
    if verbose:
        print(f"{len(SHA256)} instance files present and verified in {rel(d)}")
    return d


def _fetch_git(d, rels):
    with tempfile.TemporaryDirectory() as tmp:
        run = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True)
        run("init", "-q")
        run("remote", "add", "origin", REPO)
        run("sparse-checkout", "set", *sorted({f"{PREFIX}/{Path(r).parent}" for r in rels}))
        run("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", COMMIT)
        run("checkout", "-q", "FETCH_HEAD")
        for f in rels:
            (d / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(tmp) / PREFIX / f, d / f)
