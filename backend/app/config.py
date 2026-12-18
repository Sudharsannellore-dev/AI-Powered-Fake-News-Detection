import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = Path(os.getenv("TRUTHSCAN_ARTIFACTS", BASE_DIR / "artifacts"))
MODEL_PATH = ARTIFACTS_DIR / "model.joblib"
VECTORIZER_PATH = ARTIFACTS_DIR / "vectorizer.joblib"
METADATA_PATH = ARTIFACTS_DIR / "metadata.json"

# Uncertainty threshold (configurable): predictions whose top-class probability
# falls below this are reported as "uncertain" rather than forced fake/real.
UNCERTAINTY_THRESHOLD = float(os.getenv("TRUTHSCAN_UNCERTAINTY_THRESHOLD", "0.70"))

MAX_FILE_SIZE_MB = float(os.getenv("TRUTHSCAN_MAX_FILE_SIZE_MB", "10"))
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".docx"}
URL_TIMEOUT_S = float(os.getenv("TRUTHSCAN_URL_TIMEOUT_S", "15"))
