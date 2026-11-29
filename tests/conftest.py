import sys
from pathlib import Path

# Make `import survival` work from any cwd.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
