from pathlib import Path
from uuid import uuid4
from fastapi.testclient import TestClient
from app.api.deps import get_db
from app.core.config import settings
from app.main import app
from app.models import Dataset
from app.services.storage import remove_stored_file


def test_portable_raw_file_and_legacy_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path / 'uploads'))
    folder = settings.upload_path
    for style in ('basename', 'windows', 'posix'):
        name = uuid4().hex + '.csv'
        target = folder / name
        target.write_text('test')
        reference = {'basename': name, 'windows': 'C:\\old\\storage\\uploads\\' + name, 'posix': '/old/storage/uploads/' + name}[style]
        remove_stored_file(reference)
        assert not target.exists(), f"Legacy path cleanup failed for {style}"


def test_cleanup_rejects_traversal_non_uuid_and_symlink(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path / 'uploads'))
    folder = settings.upload_path
    name = uuid4().hex + '.csv'
    inside = folder / name; inside.write_text('keep')
    for reference in ('../' + name, '..\\' + name, 'relative/' + name, 'C:' + name, '\\relative\\' + name):
        remove_stored_file(reference)
        assert inside.exists(), f'Unexpected cleanup for {reference}'
    other = folder / 'ordinary.csv'; other.write_text('keep')
    remove_stored_file(other)
    assert other.exists()
    outside = tmp_path / (uuid4().hex + '.csv'); outside.write_text('keep')
    link = folder / outside.name
    try:
        link.symlink_to(outside)
    except OSError:  # Windows may require Developer Mode for symlinks.
        return
    remove_stored_file(link)
    assert outside.exists() and link.is_symlink()


def test_upload_persists_filename_and_removes_raw_file(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))
    def override(): yield db_session
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            response = client.post('/api/v1/datasets/upload', files={'file': ('release.csv', b'Date,Product,Quantity,Unit Price\n2026-01-01,Mouse,1,10\n', 'text/csv')})
            assert response.status_code == 201, response.text
            dataset_id = response.json()['dataset']['id']
            stored = db_session.get(Dataset, dataset_id).storage_path
            assert Path(stored).name == stored
            raw = settings.upload_path / stored
            assert raw.exists()
            assert client.delete('/api/v1/datasets/' + dataset_id).status_code == 204
            assert not raw.exists()
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_release_readiness_checks_upload_mount(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'app_env', 'production')
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path / 'uploads'))
    def override(): yield db_session
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            assert client.get('/api/v1/health/ready').status_code == 200
            blocked = tmp_path / 'blocked'; blocked.write_text('file, not directory')
            monkeypatch.setattr(settings, 'upload_dir', str(blocked))
            assert client.get('/api/v1/health/ready').status_code == 503
            assert client.get('/api/v1/health/live').status_code == 200
    finally:
        app.dependency_overrides.pop(get_db, None)
