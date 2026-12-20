import io

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile

from ..config import get_settings
from ..inference import BrainTumorPredictor, InvalidMRIImage
from ..models import User
from ..schemas import PredictionResponse
from ..security import SlidingWindowRateLimiter, validate_request_origin
from .auth import get_current_user


router = APIRouter(tags=["Inference"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})
prediction_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)


@router.post("/predict", response_model=PredictionResponse)
def predict(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
) -> dict:
    settings = get_settings()
    validate_request_origin(request, settings.app_origin, settings.trust_proxy_headers)
    if settings.rate_limit_enabled:
        prediction_limiter.check(f"predict:{user.id}")

    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400, detail="Upload a PNG, JPEG, or WEBP MRI image."
        )

    image_data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not image_data:
        raise HTTPException(status_code=400, detail="The uploaded image file is empty.")
    if len(image_data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413, detail="Image files must be 20 MB or smaller."
        )

    predictor: BrainTumorPredictor = request.app.state.predictor
    try:
        return predictor.predict(io.BytesIO(image_data))
    except InvalidMRIImage as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
