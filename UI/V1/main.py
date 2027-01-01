"""Launch drp-Toolkit UI V1."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(UI_ROOT))
from PySide6.QtWidgets import QApplication
from ui_v1.main_window import V1Window


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("drp-Toolkit V1")
    window = V1Window(ROOT)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
