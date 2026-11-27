
import os
import shutil
import uuid

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.services.video_analysis_service import process_video
from app.services.capture_context import parse_capture_start


router = APIRouter(
    prefix="/api/videos",
    tags=["Video Analysis"]
)


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


@router.post("/analyze")
def analyze_video(
    file: UploadFile = File(...),
    capture_start: str | None = Form(None),
    db: Session = Depends(get_db)
):

    if not file.filename.lower().endswith(".mp4"):
        raise HTTPException(
            status_code=400,
            detail="Only MP4 files are supported"
        )

    try:
        capture_time = parse_capture_start(capture_start)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))

    video_id = str(uuid.uuid4())

    video_dir = "data/videos"
    frame_dir = f"data/frames/{video_id}"

    os.makedirs(video_dir, exist_ok=True)

    video_path = os.path.join(
        video_dir,
        f"{video_id}.mp4"
    )

    try:
        with open(video_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        result = process_video(
            db=db,
            video_path=video_path,
            output_dir=frame_dir,
            capture_start=capture_time
        )

        return {
            "message": "Video processing completed",
            "video_id": video_id,
            **result
        }

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Video processing failed: {str(error)}"
        )

    finally:
        file.file.close()


from app.services.video_jobs import jobs


@router.post('/jobs', status_code=202)
def submit_video_job(file: UploadFile = File(...), capture_start: str | None = Form(None)):
    try:
        if not (file.filename or '').lower().endswith('.mp4'):
            raise HTTPException(status_code=400, detail='Only MP4 files are supported')
        try:
            capture_time = parse_capture_start(capture_start)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        video_id = str(uuid.uuid4())
        os.makedirs('data/videos', exist_ok=True)
        video_path = f'data/videos/{video_id}.mp4'
        with open(video_path, 'wb') as buffer:
            shutil.copyfileobj(file.file, buffer)
    finally:
        file.file.close()

    def work(progress):
        # Create the database session inside the worker, never share request sessions.
        with SessionLocal() as db:
            return process_video(db, video_path, f'data/frames/{video_id}', capture_time, progress=progress)

    job_id = jobs.submit(work)
    return {'job_id': job_id, 'status_url': f'/api/videos/jobs/{job_id}'}


@router.get('/jobs/{job_id}')
def video_job_status(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail='Job not found')
    return job
