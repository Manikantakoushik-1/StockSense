"""Safe local storage for raw uploaded CSV files."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath, PureWindowsPath
import logging
import re
from uuid import uuid4
from fastapi import UploadFile
from app.core.config import settings


@dataclass
class StoredUpload:
    path: Path
    sha256: str
    size_bytes: int


class UploadTooLargeError(ValueError):
    pass


async def store_upload(upload: UploadFile) -> StoredUpload:
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    upload_id = uuid4().hex
    final_path = settings.upload_path / f"{upload_id}.csv"
    temp_path = settings.upload_path / f".{upload_id}.part"
    digest = sha256()
    total = 0

    try:
        with temp_path.open("wb") as destination:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise UploadTooLargeError(
                        f"File exceeds the {settings.max_upload_size_mb} MB upload limit."
                    )
                digest.update(chunk)
                destination.write(chunk)

        if total == 0:
            raise ValueError("The uploaded file is empty.")

        temp_path.replace(final_path)
        return StoredUpload(
            path=final_path,
            sha256=digest.hexdigest(),
            size_bytes=total,
        )
    except Exception:
        temp_path.unlink(missing_ok=True)
        final_path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


def remove_stored_file(path: str | Path | None) -> None:
    if not path:
        return
    # Legacy rows hold absolute Windows/Linux paths; only application-generated
    # UUID filenames may be resolved under the current upload directory.
    raw = str(path)
    filename = PureWindowsPath(raw).name
    if not re.fullmatch(r"[0-9a-f]{32}\.csv", filename):
        return
    # Do not accept arbitrary relative traversal. Absolute legacy paths are
    # deliberately relocated by basename, never followed outside upload_path.
    if raw != filename and not (
        PureWindowsPath(raw).is_absolute() or PurePosixPath(raw).is_absolute()
    ):
        return
    try:
        candidate = settings.upload_path / filename
        if not candidate.is_symlink() and candidate.resolve().parent == settings.upload_path:
            candidate.unlink(missing_ok=True)
    except OSError:
        # The DB may already have committed the deletion. Report cleanup to
        # the operator rather than returning a misleading failed DB operation.
        logging.getLogger(__name__).warning("Raw upload cleanup failed for %s", filename)
