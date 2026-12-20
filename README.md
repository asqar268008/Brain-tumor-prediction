# 🧠 Brain Tumor Detection using Deep Learning (NeuroScan AI)

**NeuroScan AI v3.0.0** is an authenticated **PyTorch + FastAPI + React** application for AI-assisted brain MRI classification and structured clinical report generation.

> **Clinical Notice:** AI outputs are informational decision support only and are **not** a medical diagnosis. Always review findings with a qualified clinician alongside the full multi-sequence DICOM study.

---

## 📌 Features
- 4-class PyTorch CNN model (`glioma`, `meningioma`, `notumor`, `pituitary`) trained on brain MRI slices.
- Automatic prediction on valid PNG, JPEG, or WEBP upload with rich class details, sorted softmax probability breakdown, severity tier, urgency guidance, and key clinical considerations.
- Dedicated **`/report` Download Center** with printable A4 clinical layout, high-resolution **PDF export**, **Print**, and **structured JSON export**.
- React authentication UI with signup, login, logout, and SMTP password recovery (using URL fragment tokens so reset links never leak into server access logs).
- Hardened backend: salted `scrypt` password hashing, SHA-256 hashed session/reset tokens, sliding-window rate limiting, proxy-aware origin/HSTS checks, CSP header, decoded image format & pixel-limit checks, and background password reset email delivery.
- PostgreSQL persistence with Alembic schema migrations and configurable connection pooling.

---

## ⚙️ Requirements
- Python `>=3.15` (or [uv](https://docs.astral.sh/uv/))
- Node.js & npm (for building the frontend)
- PostgreSQL database

### Install dependencies

Using `uv` (recommended):
```bash
uv sync
```

Or using `pip`:
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate
pip install -e .
```

---

## 🚀 Running the Project

1. Create a PostgreSQL database named `neuroscan` and configure a root `.env` file (ignored by Git):
   ```dotenv
   DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/neuroscan
   ```
2. Apply Alembic migrations:
   ```bash
   alembic upgrade head
   ```
3. Build the React frontend:
   ```bash
   cd frontend
   npm install
   npm run build
   cd ..
   ```
4. Start the application:
   ```bash
   python app.py
   ```
5. Open `http://127.0.0.1:8000`, sign up or sign in, and upload a PNG, JPEG, or WEBP MRI slice (max 20 MB; DICOM is not supported).
   - Once classified, full class details and clinical considerations appear immediately.
   - Click **Download Report** / **Continue to Report Download** to open `/report`, where you can review, print, export JSON, or download the A4 PDF report.

API docs are available at `http://127.0.0.1:8000/docs`. Operational checks are available at `/health/live` and `/health/ready`.

---

## 🔧 Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | *(required)* | PostgreSQL connection URL (`postgresql+psycopg://...`). |
| `DATABASE_POOL_SIZE` | `10` | SQLAlchemy connection pool size (`>= 1`). |
| `DATABASE_MAX_OVERFLOW` | `20` | Max overflow connections (`>= 0`). |
| `MODEL_PATH` | `./model.pth` | Path to PyTorch state dict checkpoint. |
| `APP_BASE_URL` | `http://127.0.0.1:8000` | Public application URL used for reset links and origin checks. |
| `SESSION_COOKIE_SECURE` | `false` | Force `Secure` cookie flag (set `true` in production HTTPS). |
| `TRUST_PROXY_HEADERS` | `false` | Trust `X-Forwarded-Proto/Host/For` from a trusted reverse proxy. |
| `RATE_LIMIT_ENABLED` | `true` | Enable built-in sliding-window rate limiting. |
| `MAX_IMAGE_PIXELS` | `25000000` | Max decoded image pixels accepted by inference. |
| `SMTP_HOST`, `SMTP_FROM` | *(optional)* | Required to enable password reset emails. |
| `SMTP_PORT` | `587` | SMTP server port. |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | *(optional)* | SMTP credentials (`SMTP_PASSWORD` required if username is set). |
| `SMTP_STARTTLS` | `true` | Enable STARTTLS when not using SSL. |
| `SMTP_USE_SSL` | `false` | Connect using implicit SSL/TLS. |

> For multi-worker deployments, also enforce rate limits at your reverse proxy or with a shared store such as Redis.

---

## 📝 Example API Response (`POST /predict`)

```json
{
  "prediction": "notumor",
  "class_label": "No Tumor Detected",
  "confidence": 0.9982,
  "confidence_percentage": 99.82,
  "is_tumor": false,
  "probabilities": {
    "glioma": 0.0005,
    "meningioma": 0.0008,
    "notumor": 0.9982,
    "pituitary": 0.0005
  },
  "clinical_profile": {
    "display_label": "No Tumor Detected",
    "title": "Normal Scan (No Tumor Detected)",
    "category": "Unremarkable Classification",
    "urgency": "Routine Clinical Correlation",
    "description": "...",
    "recommendation": "...",
    "key_considerations": ["..."],
    "severity": "normal",
    "is_tumor": false
  },
  "image_metadata": {
    "format": "JPEG",
    "width": 512,
    "height": 512
  },
  "model_info": {
    "architecture": "PyTorch 4-Class CNN",
    "version": "3.0.0",
    "device": "cpu",
    "inference_ms": 28.4
  }
}
```

---

## 🧪 Tests

```bash
python -m unittest discover -s tests -v
```
