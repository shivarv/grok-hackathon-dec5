import sys
from pathlib import Path

# Make the backend package (``app``) importable when running pytest from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
