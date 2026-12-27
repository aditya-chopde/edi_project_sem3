import os
from pathlib import Path

from dotenv import load_dotenv


BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")

DATASET_DIR = Path(
    os.getenv("ITIHASA_DATASET_DIR", str(BACKEND_DIR / "dataset"))
).expanduser().resolve()
RAW_DIR = DATASET_DIR / "raw"
PROCESSED_DIR = DATASET_DIR / "processed"
INDEX_DIR = DATASET_DIR / "index"
MODEL_CACHE_DIR = DATASET_DIR / "models"
DB_PATH = DATASET_DIR / "itihasa.db"

FAISS_INDEX_PATH = INDEX_DIR / "faiss.index"
BM25_INDEX_PATH = INDEX_DIR / "bm25.pkl"
FAISS_META_PATH = INDEX_DIR / "faiss_meta.pkl"

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".tiff",
    ".tif",
    ".bmp",
    ".txt",
    ".md",
    ".htm",
    ".html",
    ".docx",
    ".epub",
    ".csv",
}
CHUNK_SIZE = int(os.getenv("ITIHASA_CHUNK_SIZE", "512"))
CHUNK_OVERLAP = int(os.getenv("ITIHASA_CHUNK_OVERLAP", "90"))
TIKTOKEN_ENCODING = os.getenv("ITIHASA_TIKTOKEN_ENCODING", "cl100k_base")
CHUNK_SEPARATORS = [
    "\n\n------------------------------------------------------------------------\n\n",
    "\n\n",
    r"\n(?=[0-9]{8}[a-zA-Z ])",
    " ",
]
EMBEDDING_MODEL = os.getenv(
    "ITIHASA_EMBEDDING_MODEL", "intfloat/multilingual-e5-base"
)
EMBEDDING_DEVICE = os.getenv("ITIHASA_EMBEDDING_DEVICE", "auto")
EMBEDDING_BATCH_SIZE = int(os.getenv("ITIHASA_EMBEDDING_BATCH_SIZE", "32"))
RERANKER_MODEL = os.getenv(
    "ITIHASA_RERANKER_MODEL", "BAAI/bge-reranker-v2-m3"
)
RERANKER_DEVICE = os.getenv("ITIHASA_RERANKER_DEVICE", "auto")
RERANKER_MAX_LENGTH = int(os.getenv("ITIHASA_RERANKER_MAX_LENGTH", "512"))
RERANKER_BATCH_SIZE = int(os.getenv("ITIHASA_RERANKER_BATCH_SIZE", "8"))
OCR_DPI = 300
OCR_LANGS = os.getenv("TESSERACT_LANGS", "eng+hin+mar")
OCR_WORKERS = int(os.getenv("ITIHASA_OCR_WORKERS", "2"))
if OCR_WORKERS < 1:
    raise ValueError("ITIHASA_OCR_WORKERS must be at least one")
INDEX_BATCH_WINDOW_SECONDS = 0.25
INDEX_BATCH_MAX_DOCUMENTS = 16
INDEX_QUEUE_MAX_DOCUMENTS = 32
INGESTION_QUEUE_MAX_DOCUMENTS = 32
DENSE_TOP_K = 30
SPARSE_TOP_K = 30
FUSED_TOP_K = 10
RERANKED_TOP_K = 5
RRF_K = 60
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
).rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
OLLAMA_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "30"))
if OLLAMA_TIMEOUT_SECONDS <= 0:
    raise ValueError("OLLAMA_TIMEOUT_SECONDS must be greater than zero")
OLLAMA_KEEP_ALIVE = os.getenv("ITIHASA_OLLAMA_KEEP_ALIVE", "15m").strip()
if not OLLAMA_KEEP_ALIVE:
    raise ValueError("ITIHASA_OLLAMA_KEEP_ALIVE must not be empty")
OLLAMA_NUM_PREDICT = int(os.getenv("ITIHASA_OLLAMA_NUM_PREDICT", "160"))
if OLLAMA_NUM_PREDICT < 1:
    raise ValueError("ITIHASA_OLLAMA_NUM_PREDICT must be at least one")
OLLAMA_NUM_THREAD = int(os.getenv("ITIHASA_OLLAMA_NUM_THREAD", "8"))
if OLLAMA_NUM_THREAD < 1:
    raise ValueError("ITIHASA_OLLAMA_NUM_THREAD must be at least one")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ITIHASA_CORS_ORIGINS", "http://localhost:3000"
    ).split(",")
    if origin.strip()
] or ["http://localhost:3000"]
LOG_LEVEL = os.getenv("ITIHASA_LOG_LEVEL", "INFO").upper()
if LOG_LEVEL not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
    raise ValueError(
        "ITIHASA_LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL"
    )
