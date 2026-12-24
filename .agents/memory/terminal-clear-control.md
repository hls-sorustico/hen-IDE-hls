---
name: Terminal clear control
description: Keep visual output clearing separate from process interruption and session shutdown.
---

In hen-IDE, the terminal “Limpar” control (`mdi.delete-sweep`) clears only the visible console output. It must not stop the shell or its child processes, and its label should remain “Limpar”.

**Why:** The user explicitly reserved this control for visual clearing; tying it to process termination would be destructive and unexpected.

**How to apply:** Keep process interruption and session shutdown on separate, explicitly labeled controls or lifecycle actions.
