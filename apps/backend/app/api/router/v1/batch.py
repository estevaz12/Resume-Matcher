# apps/backend/app/api/router/v1/batch.py
import logging, traceback, zipfile, io
from uuid import uuid4
from typing import List

from fastapi import APIRouter, UploadFile, File, Depends, Request, Query, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import get_db_session
from app.services import ResumeService, JobService, ScoreImprovementService
from app.services import ResumeNotFoundError, JobNotFoundError

logger = logging.getLogger(__name__)
batch_router = APIRouter()


@batch_router.post(
    "/upload_and_match",
    summary="Upload a ZIP of resumes and immediately score them against a job"
)
async def upload_and_match(
    request: Request,
    job_id: str = Query(..., description="Job ID to match against"),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Accepts a ZIP archive of resumes (PDF/DOCX), stores them, and immediately
    scores each against the given job_id. Returns {filename, resume_id, score}.
    """
    request_id = getattr(request.state, "request_id", str(uuid4()))
    results: List[dict] = []

    try:
        # Validate job exists
        job_service = JobService(db)
        job_data = await job_service.get_job_with_processed_data(job_id=job_id)
        if not job_data:
            raise JobNotFoundError(message=f"Job {job_id} not found")

        contents = await file.read()
        with zipfile.ZipFile(io.BytesIO(contents)) as z:
            resume_service = ResumeService(db)
            score_service = ScoreImprovementService(db=db)

            for name in z.namelist():
                if not (name.endswith(".pdf") or name.endswith(".docx")):
                    continue
                try:
                    resume_bytes = z.read(name)
                    content_type = (
                        "application/pdf"
                        if name.endswith(".pdf")
                        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    )
                    resume_id = await resume_service.convert_and_store_resume(
                        file_bytes=resume_bytes,
                        file_type=content_type,
                        filename=name,
                        content_type="md",
                    )
                    improvements = await score_service.run(
                        resume_id=resume_id,
                        job_id=job_id,
                    )

                    personalInfo = improvements.get("resume_preview").get("personalInfo")

                    results.append({
                        "filename": name,
                        "resume_id": resume_id,
                        "score": improvements.get("original_score"),
                        "name": personalInfo.get("name"),
                        "email": personalInfo.get("email"),
                        "phone": personalInfo.get("phone"),
                    })
                except Exception as e:
                    logger.error(f"Error processing {name}: {str(e)} - {traceback.format_exc()}")
                    results.append({"filename": name, "error": str(e)})

        return JSONResponse(
            content={"request_id": request_id, "results": results},
            headers={"X-Request-ID": request_id},
        )

    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Invalid ZIP file")
    except (ResumeNotFoundError, JobNotFoundError) as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Upload+Match error: {str(e)} - {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail="Failed to process ZIP archive")