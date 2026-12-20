import io
import unittest
from pathlib import Path

from PIL import Image

from brain_tumor_prediction.inference import (
    CLASSES,
    BrainTumorPredictor,
    InvalidMRIImage,
    _round_probabilities,
)


MODEL_PATH = Path(__file__).resolve().parents[1] / "model.pth"


def _make_image_bytes(fmt: str, size: tuple[int, int] = (64, 64)) -> io.BytesIO:
    buf = io.BytesIO()
    image = Image.new("RGB", size, color=(80, 80, 80))
    image.save(buf, format=fmt)
    buf.seek(0)
    return buf


class InferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.predictor = BrainTumorPredictor(MODEL_PATH, max_image_pixels=500_000)

    def test_round_probabilities_sums_to_one(self) -> None:
        cases = [
            [1 / 3, 1 / 3, 1 / 3, 0.0],
            [0.25004, 0.25004, 0.25004, 0.24988],
            [0.99991, 0.00003, 0.00003, 0.00003],
        ]
        for raw in cases:
            rounded = _round_probabilities(raw, decimals=4)
            self.assertAlmostEqual(sum(rounded), 1.0, places=6)
            self.assertTrue(all(value >= 0.0 for value in rounded))

    def test_valid_png_prediction_returns_enriched_payload(self) -> None:
        result = self.predictor.predict(_make_image_bytes("PNG"))
        self.assertIn(result["prediction"], CLASSES)
        self.assertAlmostEqual(sum(result["probabilities"].values()), 1.0, places=4)
        self.assertEqual(
            result["confidence"],
            result["probabilities"][result["prediction"]],
        )
        self.assertEqual(result["image_metadata"]["format"], "PNG")
        self.assertEqual(result["image_metadata"]["width"], 64)
        self.assertEqual(result["image_metadata"]["height"], 64)
        self.assertIn("key_considerations", result["clinical_profile"])
        self.assertIn("urgency", result["clinical_profile"])
        self.assertIn("category", result["clinical_profile"])
        self.assertIn("inference_ms", result["model_info"])

    def test_rejects_disallowed_image_format(self) -> None:
        with self.assertRaises(InvalidMRIImage):
            self.predictor.predict(_make_image_bytes("BMP"))

    def test_rejects_corrupted_bytes(self) -> None:
        with self.assertRaises(InvalidMRIImage):
            self.predictor.predict(io.BytesIO(b"not-an-image"))

    def test_rejects_oversized_resolution(self) -> None:
        with self.assertRaises(InvalidMRIImage):
            self.predictor.predict(_make_image_bytes("PNG", size=(1000, 1000)))


if __name__ == "__main__":
    unittest.main()
