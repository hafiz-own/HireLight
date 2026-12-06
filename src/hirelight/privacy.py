"""Safe deletion of the user's data folder (`hirelight delete-my-data`, FD-8)."""

import shutil
from pathlib import Path


def unsafe_reason(path: Path) -> str | None:
    """Return why deleting the contents of `path` would be dangerous, or `None` if it is safe.

    Guards against a mistyped `HIRELIGHT_DATA_DIR` pointing at the root, the home folder, the
    current folder (or a parent of it) or a project folder.
    """
    resolved = path.resolve()
    cwd = Path.cwd().resolve()
    if resolved == Path(resolved.anchor):
        return "it is the filesystem root"
    if resolved == Path.home().resolve():
        return "it is the home folder"
    if resolved == cwd or resolved in cwd.parents:
        return "it is the current folder or one of its parents"
    if (resolved / ".git").exists() or (resolved / "pyproject.toml").exists():
        return "it looks like a project folder (.git or pyproject.toml)"
    return None


def delete_contents(path: Path) -> list[Path]:
    """Delete everything inside `path`, keep `path` itself, and return what was deleted.

    Symlinks are removed as links; their targets are never followed.
    """
    deleted = []
    for entry in sorted(path.iterdir()):
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
        deleted.append(entry)
    return deleted
