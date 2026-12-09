"""Build a QGIS-installable plugin archive from the repository root."""

from configparser import ConfigParser
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

PLUGIN_NAME = "clip_reproject"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNTIME_FILES = (
    "__init__.py",
    "clip_reproject.py",
    "clip_reproject_dialog.py",
    "clip_reproject_dialog_base.ui",
    "error_handling.py",
    "icon.png",
    "metadata.txt",
    "processor.py",
    "validators.py",
)


def build() -> Path:
    """Create the versioned ZIP and return its path.

    Raises:
        FileNotFoundError: A runtime file is missing.
        ValueError: The plugin version cannot be used in an archive filename.
    """
    for name in RUNTIME_FILES:
        if not (PROJECT_ROOT / name).is_file():
            raise FileNotFoundError(PROJECT_ROOT / name)

    metadata = ConfigParser(interpolation=None)
    metadata.read(PROJECT_ROOT / "metadata.txt", encoding="utf-8")
    version = metadata["general"]["version"]
    if not version or not all(part.isascii() and part.isdecimal() for part in version.split(".")):
        raise ValueError(f"Invalid plugin version: {version!r}")

    destination = PROJECT_ROOT / "dist" / f"{PLUGIN_NAME}-{version}.zip"
    destination.parent.mkdir(exist_ok=True)
    files = [PROJECT_ROOT / name for name in RUNTIME_FILES]
    files.extend(sorted((PROJECT_ROOT / "i18n").glob("*.qm")))
    with ZipFile(destination, "w", ZIP_DEFLATED) as archive:
        for path in files:
            relative_path = path.relative_to(PROJECT_ROOT).as_posix()
            archive.write(path, f"{PLUGIN_NAME}/{relative_path}")
    return destination


if __name__ == "__main__":
    print(build())
