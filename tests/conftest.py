import os
import sys
import tempfile
from pathlib import Path

# Isolated DB + no network before any backend module is imported.
_tmp = Path(tempfile.mkdtemp(prefix="meridian-test-"))
os.environ["SPORTS_DESK_DB"] = str(_tmp / "test.db")
os.environ["USE_MOCK_DATA"] = "true"
os.environ["FX_LIVE"] = "0"
os.environ.pop("YOUTUBE_LIVE_CHAT_ID", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
