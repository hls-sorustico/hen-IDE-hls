---
name: MotorLoader UI event pumping
description: Keep GUI repainting responsive during engine imports without making the loader depend on Qt.
---

MotorLoader remains independent of Qt; GUI callers may inject an optional callback to process events between module imports. MainWindow's callback should pump only on the UI thread and exclude user input.

**Why:** The app needs to repaint its loading overlay between engine imports, while the loader and its tests must remain usable without PySide6.

**How to apply:** When adding or changing boot-time imports, keep event pumping at the GUI boundary and do not import Qt from MotorLoader.
