"""Sync the local unpacked copy and verify it and the ZIP against game."""
import datetime
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GAME = (ROOT / "game").resolve()
STEM = "Obratnaya_storona_kholsta"
RELEASE = (ROOT / (STEM + "_prototype_v1") / STEM).resolve()
ARCHIVE = ROOT / (STEM + "_prototype_v1.zip")
assert RELEASE.is_relative_to(ROOT) and RELEASE != GAME and not RELEASE.is_relative_to(GAME)


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def files(root):
    return {path.relative_to(root).as_posix(): path for path in root.rglob("*") if path.is_file()}


def main():
    expected = files(GAME)
    previous = files(RELEASE)
    extra = sorted(previous.keys() - expected.keys())
    stamp = datetime.datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    retired = (HERE / "retired_unpacked_images" / stamp).resolve()
    assert retired.is_relative_to(HERE)
    for rel in extra:
        assert rel.startswith(("assets/backgrounds/", "assets/characters/")) and rel.endswith(".png"), rel
    digests = {rel: file_hash(path) for rel, path in expected.items()}
    zip_hashes = {}
    with zipfile.ZipFile(ARCHIVE) as package:
        for item in package.infolist():
            assert item.filename.startswith(STEM + "/")
            rel = item.filename[len(STEM) + 1 :]
            assert rel in expected and rel not in zip_hashes, rel
            with package.open(item) as source:
                zip_hashes[rel] = hashlib.file_digest(source, "sha256").hexdigest()
    assert zip_hashes == digests, "ZIP differs from game"
    moved = []
    for rel in extra:
        source, destination = previous[rel], (retired / rel).resolve()
        assert source.resolve().is_relative_to(RELEASE) and destination.is_relative_to(retired)
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.replace(destination)
        moved.append(rel)
    copied = 0
    for rel, source in expected.items():
        destination = (RELEASE / rel).resolve()
        assert destination.is_relative_to(RELEASE), rel
        if not destination.is_file() or file_hash(destination) != digests[rel]:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied += 1
    assert {rel: file_hash(p) for rel, p in files(RELEASE).items()} == digests
    report = {
        "archive_sha256": file_hash(ARCHIVE),
        "files_identical_in_game_zip_and_unpacked": len(digests),
        "unpacked_files_updated": copied,
        "unpacked_unused_images_archived": moved,
        "unpacked_quarantine": retired.relative_to(ROOT).as_posix() if moved else None,
    }
    (HERE / "release_sync.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({**report, "unpacked_unused_images_archived": len(moved)}))


if __name__ == "__main__":
    main()
