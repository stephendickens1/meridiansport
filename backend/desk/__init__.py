"""AI presenter desk: script engine (Claude), voices (TTS) and presenter roster."""
from .presenters import PRESENTERS  # noqa: F401
from .script import DeskEngine  # noqa: F401
from .tts import Voices  # noqa: F401
from .places import region_name  # noqa: F401
