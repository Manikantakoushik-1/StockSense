from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import delete, insert, select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.core.config import settings
from app.models import Dataset, SalesRecord, User
from app.core.security import get_current_user, require_dataset_owner
from app.schemas.dataset import (
    DatasetRead, DatasetUploadResponse, DatasetPreviewResponse, SalesRecordRead,
)
from app.services.ingestion import analyze_csv, CSVValidationError
from app.services.storage import (
    store_upload, remove_stored_file, UploadTooLargeError,
)
from app.services.inventory import initialize_inventory_from_sales_rows

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.post(
    "/upload",
    response_model=DatasetUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_dataset(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    filename = Path(file.filename or "retail-data.csv").name
    if Path(filename).suffix.lower() != ".csv":
        raise HTTPException(status_code=415, detail="Only .csv files are supported.")

    try:
        stored = await store_upload(file)
    except UploadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        existing = db.scalar(
            select(Dataset).where(Dataset.owner_id == user.id, Dataset.content_sha256 == stored.sha256)
        )
        if existing:
            remove_stored_file(stored.path)
            return DatasetUploadResponse(
                dataset=existing,
                duplicate=True,
                message="This exact CSV has already been imported. Existing dataset returned.",
            )

        result = analyze_csv(stored.path)
        dataset_id = str(uuid4())
        dataset = Dataset(
            id=dataset_id,
            owner_id=user.id,
            name=Path(filename).stem[:180] or "Retail dataset",
            original_filename=filename[:255],
            storage_path=stored.path.name,  # Portable across Windows and Linux containers.
            content_sha256=stored.sha256,
            status="ready",
            rows_received=result.rows_received,
            accepted_rows=result.accepted_rows,
            rejected_rows=result.rejected_rows,
            columns=result.columns,
            quality_report=result.quality_report,
            date_min=result.date_min,
            date_max=result.date_max,
        )
        db.add(dataset)
        db.flush()

        mappings = [
            {"dataset_id": dataset_id, **record}
            for record in result.records
        ]
        # Chunk bulk inserts so larger files do not create one oversized DB statement.
        chunk_size = 2000
        for start in range(0, len(mappings), chunk_size):
            db.execute(insert(SalesRecord), mappings[start:start + chunk_size])

        # Create current inventory positions and default replenishment policies
        # in the same transaction as the sales import.
        initialize_inventory_from_sales_rows(db, dataset_id, result.records)

        db.commit()
        db.refresh(dataset)
        return DatasetUploadResponse(
            dataset=dataset,
            duplicate=False,
            message=f"Imported {result.accepted_rows:,} valid rows.",
        )
    except CSVValidationError as exc:
        db.rollback()
        remove_stored_file(stored.path)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        remove_stored_file(stored.path)
        raise HTTPException(
            status_code=409,
            detail="The dataset could not be saved because a matching import already exists. Refresh and retry.",
        ) from exc
    except Exception:
        db.rollback()
        remove_stored_file(stored.path)
        raise


@router.get("", response_model=list[DatasetRead])
def list_datasets(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    statement = select(Dataset).where(Dataset.owner_id == user.id).order_by(Dataset.created_at.desc())
    return list(db.scalars(statement).all())


@router.get("/{dataset_id}", response_model=DatasetRead, dependencies=[Depends(require_dataset_owner)])
def get_dataset(dataset_id: str, db: Session = Depends(get_db)):
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


@router.get("/{dataset_id}/preview", response_model=DatasetPreviewResponse, dependencies=[Depends(require_dataset_owner)])
def preview_dataset(
    dataset_id: str,
    limit: int = 25,
    db: Session = Depends(get_db),
):
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    safe_limit = min(max(limit, 1), 100)
    total = db.scalar(
        select(func.count(SalesRecord.id)).where(SalesRecord.dataset_id == dataset_id)
    ) or 0
    statement = (
        select(SalesRecord)
        .where(SalesRecord.dataset_id == dataset_id)
        .order_by(SalesRecord.transaction_date.asc(), SalesRecord.id.asc())
        .limit(safe_limit)
    )
    records = list(db.scalars(statement).all())
    return DatasetPreviewResponse(
        dataset_id=dataset_id,
        total_rows=int(total),
        limit=safe_limit,
        records=records,
    )


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_dataset_owner)])
def delete_dataset(dataset_id: str, db: Session = Depends(get_db)):
    dataset = db.get(Dataset, dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    stored_path = dataset.storage_path
    db.delete(dataset)
    db.commit()
    remove_stored_file(stored_path)
    return None
