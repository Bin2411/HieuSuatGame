import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("HIEUSUATGAME_DATA_DIR", tempfile.mkdtemp(prefix="hsg-test-"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
