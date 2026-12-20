import threading
import time
from pathlib import Path
from typing import Any

import torch
import torch.nn as nn
import torch.nn.functional as F
import torchvision.transforms as transforms
from PIL import Image, ImageOps, UnidentifiedImageError

from . import __version__


CLASSES = ("glioma", "meningioma", "notumor", "pituitary")
ALLOWED_IMAGE_FORMATS = frozenset({"PNG", "JPEG", "WEBP"})
DEFAULT_MAX_IMAGE_PIXELS = 25_000_000

CLINICAL_PROFILES: dict[str, dict[str, Any]] = {
    "glioma": {
        "display_label": "Glioma",
        "title": "Glioma Detected",
        "category": "Intra-axial Primary Brain Tumor",
        "urgency": "High Priority Review",
        "description": (
            "Gliomas originate in the glial support cells of the central nervous system "
            "(astrocytes, oligodendrocytes, or ependymal cells). They range from low-grade "
            "to high-grade lesions (such as glioblastoma) and may infiltrate surrounding brain parenchyma."
        ),
        "recommendation": (
            "Prompt neuro-oncological evaluation, contrast-enhanced 3T MRI (T1+C, T2/FLAIR, DWI), "
            "and multidisciplinary tumor board review are recommended."
        ),
        "key_considerations": [
            "Assess lesion margins, peritumoral edema, and midline shift across full MRI sequences.",
            "Compare with prior imaging and correlate with neurological symptoms (headache, seizures, deficits).",
            "Molecular profiling (e.g., IDH, 1p/19q, MGMT) is required after clinical/pathological confirmation.",
        ],
        "severity": "high",
        "is_tumor": True,
    },
    "meningioma": {
        "display_label": "Meningioma",
        "title": "Meningioma Detected",
        "category": "Extra-axial Meningeal Tumor",
        "urgency": "Specialist Consultation",
        "description": (
            "Meningiomas arise from the arachnoid cap cells of the meninges covering the brain and "
            "spinal cord. Most are slow-growing and benign (WHO Grade I), though mass effect or "
            "adjacent vascular involvement can cause neurological symptoms."
        ),
        "recommendation": (
            "Neurosurgical consultation is recommended to evaluate lesion volume, dural attachment, "
            "peritumoral edema, and whether active surveillance, radiosurgery, or resection is appropriate."
        ),
        "key_considerations": [
            "Confirm extra-axial location and evaluate potential dural tail on contrast-enhanced sequences.",
            "Document mass effect on adjacent cortex, cranial nerves, or venous sinuses.",
            "Longitudinal MRI follow-up helps establish growth velocity for asymptomatic lesions.",
        ],
        "severity": "moderate",
        "is_tumor": True,
    },
    "pituitary": {
        "display_label": "Pituitary Adenoma",
        "title": "Pituitary Tumor Detected",
        "category": "Sellar / Parasellar Neoplasm",
        "urgency": "Endocrine & Neurosurgical Review",
        "description": (
            "Pituitary adenomas arise within the sella turcica of the skull base. They may be "
            "hormone-secreting (such as prolactinomas, somatotroph, or corticotroph adenomas) "
            "or non-functioning, and larger lesions can compress the optic chiasm."
        ),
        "recommendation": (
            "Dedicated pituitary-protocol MRI, comprehensive endocrinological hormone panel, "
            "and automated perimetry visual field testing are advised alongside neurosurgical review."
        ),
        "key_considerations": [
            "Evaluate optic chiasm displacement or cavernous sinus invasion on thin-slice coronal imaging.",
            "Screen baseline endocrine axes (prolactin, IGF-1, TSH/free T4, cortisol, LH/FSH).",
            "Distinguish microadenoma (<10 mm) from macroadenoma (≥10 mm) to guide therapy.",
        ],
        "severity": "moderate",
        "is_tumor": True,
    },
    "notumor": {
        "display_label": "No Tumor Detected",
        "title": "Normal Scan (No Tumor Detected)",
        "category": "Unremarkable Classification",
        "urgency": "Routine Clinical Correlation",
        "description": (
            "The submitted MRI slice demonstrates no apparent glioma, meningioma, or pituitary "
            "mass lesion within the trained model's four-class classification parameters."
        ),
        "recommendation": (
            "Routine clinical correlation is recommended. Consult a licensed radiologist or "
            "physician if symptoms persist, worsen, or new neurological signs develop."
        ),
        "key_considerations": [
            "Single-slice screening cannot rule out lesions present on other slices or imaging planes.",
            "Subtle non-neoplastic pathologies (vascular, infectious, demyelinating) are outside this model's scope.",
            "Review the complete multi-sequence DICOM study with a qualified radiologist when clinically indicated.",
        ],
        "severity": "normal",
        "is_tumor": False,
    },
}


class InvalidMRIImage(ValueError):
    pass


class Net(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.conv1 = nn.Conv2d(3, 6, 5)
        self.pool = nn.MaxPool2d(2, 2)
        self.conv2 = nn.Conv2d(6, 16, 5)
        with torch.no_grad():
            flattened_size = self._convolutions(torch.zeros(1, 3, 224, 224)).numel()
        self.fc1 = nn.Linear(flattened_size, 120)
        self.fc2 = nn.Linear(120, 84)
        self.fc3 = nn.Linear(84, len(CLASSES))

    def _convolutions(self, inputs: torch.Tensor) -> torch.Tensor:
        inputs = self.pool(F.relu(self.conv1(inputs)))
        return self.pool(F.relu(self.conv2(inputs)))

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        inputs = self._convolutions(inputs)
        inputs = inputs.view(inputs.size(0), -1)
        inputs = F.relu(self.fc1(inputs))
        inputs = F.relu(self.fc2(inputs))
        return self.fc3(inputs)


def _round_probabilities(raw_probs: list[float], decimals: int = 4) -> list[float]:
    """Round probabilities using largest-remainder so they sum to exactly 1.0."""
    scale = 10**decimals
    scaled = [max(0.0, p) * scale for p in raw_probs]
    floors = [int(value) for value in scaled]
    remainder = scale - sum(floors)
    if remainder > 0:
        order = sorted(
            range(len(scaled)),
            key=lambda i: scaled[i] - floors[i],
            reverse=True,
        )
        for index in order[:remainder]:
            floors[index] += 1
    elif remainder < 0:
        order = sorted(
            range(len(scaled)),
            key=lambda i: scaled[i] - floors[i],
        )
        for index in order[: abs(remainder)]:
            if floors[index] > 0:
                floors[index] -= 1
    return [value / scale for value in floors]


class BrainTumorPredictor:
    def __init__(
        self, model_path: Path, max_image_pixels: int = DEFAULT_MAX_IMAGE_PIXELS
    ) -> None:
        if not model_path.is_file():
            raise FileNotFoundError(f"Model checkpoint not found at: {model_path}")

        self.max_image_pixels = max_image_pixels
        self._inference_lock = threading.Lock()
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = Net().to(self.device)
        state_dict = torch.load(model_path, map_location=self.device, weights_only=True)
        self.model.load_state_dict(state_dict)
        self.model.eval()
        self.transform = transforms.Compose(
            [
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5]),
            ]
        )

    def predict(self, image_file: Any) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            with Image.open(image_file) as image:
                image_format = (image.format or "").upper()
                if image_format not in ALLOWED_IMAGE_FORMATS:
                    raise InvalidMRIImage(
                        "Unsupported image format. Upload a valid PNG, JPEG, or WEBP MRI image."
                    )
                width, height = image.size
                if width <= 0 or height <= 0 or width * height > self.max_image_pixels:
                    raise InvalidMRIImage(
                        "Image resolution is invalid or exceeds the allowed maximum size."
                    )
                normalized = ImageOps.exif_transpose(image).convert("RGB")
                tensor = self.transform(normalized).unsqueeze(0).to(self.device)
        except InvalidMRIImage:
            raise
        except (
            UnidentifiedImageError,
            OSError,
            Image.DecompressionBombError,
            ValueError,
        ) as exc:
            raise InvalidMRIImage(
                "Invalid image. Upload a valid PNG, JPEG, or WEBP MRI image."
            ) from exc

        with self._inference_lock, torch.inference_mode():
            logits = self.model(tensor)
            probabilities_tensor = torch.softmax(logits, dim=1)[0]
            predicted_index = int(torch.argmax(probabilities_tensor).item())
            raw_probabilities = [float(value) for value in probabilities_tensor.tolist()]

        rounded_probabilities = _round_probabilities(raw_probabilities, decimals=4)
        prediction = CLASSES[predicted_index]
        confidence = rounded_probabilities[predicted_index]
        profile = CLINICAL_PROFILES[prediction]
        inference_ms = round((time.perf_counter() - started) * 1000, 1)

        return {
            "prediction": prediction,
            "class_label": profile["display_label"],
            "confidence": confidence,
            "confidence_percentage": round(confidence * 100, 2),
            "is_tumor": profile["is_tumor"],
            "probabilities": {
                class_name: rounded_probabilities[index]
                for index, class_name in enumerate(CLASSES)
            },
            "clinical_profile": profile,
            "image_metadata": {
                "format": image_format,
                "width": width,
                "height": height,
            },
            "model_info": {
                "architecture": "PyTorch 4-Class CNN",
                "version": __version__,
                "device": str(self.device),
                "inference_ms": inference_ms,
            },
        }
