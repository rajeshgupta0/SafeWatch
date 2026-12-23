import os
import sys
import tempfile
from pathlib import Path

os.environ["SAFEWATCH_DATA"] = tempfile.mkdtemp()  # never touch the real database
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
