"""PyInstaller entry point (absolute imports only)."""
import sys

from src.main import main

if __name__ == "__main__":
    sys.exit(main())
