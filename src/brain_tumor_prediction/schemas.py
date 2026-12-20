from pydantic import BaseModel, ConfigDict, Field


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=12, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str


class UserEnvelope(BaseModel):
    user: UserResponse


class ClinicalProfile(BaseModel):
    display_label: str
    title: str
    category: str
    urgency: str
    description: str
    recommendation: str
    key_considerations: list[str]
    severity: str
    is_tumor: bool


class ImageMetadata(BaseModel):
    format: str
    width: int
    height: int


class ModelInfo(BaseModel):
    architecture: str
    version: str
    device: str
    inference_ms: float


class PredictionResponse(BaseModel):
    prediction: str
    class_label: str
    confidence: float
    confidence_percentage: float
    is_tumor: bool
    probabilities: dict[str, float]
    clinical_profile: ClinicalProfile
    image_metadata: ImageMetadata
    model_info: ModelInfo
