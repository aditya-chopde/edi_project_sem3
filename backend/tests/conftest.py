import os
import tempfile
from pathlib import Path


_test_dataset = tempfile.TemporaryDirectory(prefix="itihasa-tests-")
os.environ["ITIHASA_DATASET_DIR"] = str(Path(_test_dataset.name) / "dataset")
