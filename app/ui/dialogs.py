"""Themed modal dialogs. CustomTkinter ships no messagebox replacement, so the
native `tkinter.messagebox` (old-style) is replaced here with CTk dialogs that
follow the matrix theme. The native file dialogs (`filedialog`) stay system-
provided, since theming those is not possible.
"""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ..i18n import _


class _Dialog(ctk.CTkToplevel):
    """Modal themed dialog: title + wrapping message + a button row."""

    def __init__(self, parent, title: str, message: str, buttons: list[tuple[str, object]]):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.result: object | None = None
        self.transient(parent)

        self._build(message, buttons)
        self._center_over(parent)
        self.grab_set()

    def _build(self, message: str, buttons: list[tuple[str, object]]) -> None:
        frame = ctk.CTkFrame(self)
        frame.pack(fill="both", expand=True, padx=14, pady=14)

        ctk.CTkLabel(frame, text=self.title(), font=("TkDefaultFont", 13, "bold")).pack(
            anchor="w", pady=(0, 8)
        )
        ctk.CTkLabel(frame, text=message, wraplength=380, justify="left", anchor="w").pack(
            fill="x", pady=(0, 14)
        )

        button_row = ctk.CTkFrame(frame, fg_color="transparent")
        button_row.pack(fill="x")
        for i, (label, value) in enumerate(buttons):
            if i > 0:
                # Non-primary buttons render as a muted outline style.
                btn = ctk.CTkButton(
                    button_row,
                    text=label,
                    width=100,
                    fg_color="transparent",
                    border_width=2,
                    border_color="#008F11",
                    text_color="#00FF00",
                    hover_color="#003B00",
                    command=lambda v=value: self._finish(v),
                )
            else:
                btn = ctk.CTkButton(
                    button_row, text=label, width=100, command=lambda v=value: self._finish(v)
                )
            btn.pack(side="right", padx=(6, 0) if i > 0 else (0, 0))

    def _center_over(self, parent) -> None:
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _finish(self, value: object) -> None:
        self.result = value
        self.destroy()


def ask_yes_no(parent, title: str, message: str) -> bool:
    """Themed Yes/No confirmation (blocks like tkinter.messagebox)."""
    dialog = _Dialog(parent, title, message, [(_("dialog.yes"), True), (_("dialog.no"), False)])
    parent.wait_window(dialog)
    return bool(dialog.result)


def show_info(parent, title: str, message: str) -> None:
    """Themed info box with a single OK button."""
    dialog = _Dialog(parent, title, message, [(_("dialog.ok"), True)])
    parent.wait_window(dialog)


def show_error(parent, title: str, message: str) -> None:
    """Themed error box with a single OK button."""
    dialog = _Dialog(parent, title, message, [(_("dialog.ok"), True)])
    parent.wait_window(dialog)


class _TextDialog(ctk.CTkToplevel):
    """Modal themed text-input dialog (OK / Cancel), used for renaming."""

    def __init__(self, parent, title: str, message: str, initial: str):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.result: str | None = None
        self.transient(parent)

        frame = ctk.CTkFrame(self)
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(frame, text=title, font=("TkDefaultFont", 13, "bold")).pack(
            anchor="w", pady=(0, 8)
        )
        ctk.CTkLabel(frame, text=message, anchor="w").pack(fill="x", pady=(0, 6))
        self._entry = ctk.CTkEntry(frame, width=380)
        self._entry.insert(0, initial)
        self._entry.pack(fill="x", pady=(0, 14))
        self._entry.bind("<Return>", lambda _e: self._finish_ok())
        self._entry.bind("<Escape>", lambda _e: self._finish_cancel())
        self.bind("<Escape>", lambda _e: self._finish_cancel())

        button_row = ctk.CTkFrame(frame, fg_color="transparent")
        button_row.pack(fill="x")
        ctk.CTkButton(
            button_row,
            text=_("dialog.cancel"),
            width=100,
            fg_color="transparent",
            border_width=2,
            border_color="#008F11",
            text_color="#00FF00",
            hover_color="#003B00",
            command=self._finish_cancel,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(button_row, text=_("dialog.ok"), width=100, command=self._finish_ok).pack(
            side="right"
        )

        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self._entry.focus_set()
        self._entry.select_range(0, "end")
        self.grab_set()

    def _finish_ok(self) -> None:
        self.result = self._entry.get()
        self.destroy()

    def _finish_cancel(self) -> None:
        self.result = None
        self.destroy()


def ask_text(parent, title: str, message: str, initial: str = "") -> str | None:
    """Themed single-line text prompt; returns None on Cancel/Escape."""
    dialog = _TextDialog(parent, title, message, initial)
    parent.wait_window(dialog)
    return dialog.result


class _CopyDialog(ctk.CTkToplevel):
    """Themed modal dialog to pick the target agent for copying a conversation."""

    def __init__(
        self,
        parent,
        title: str,
        prompt: str,
        workspace: str,
        targets: list[tuple[str, str]],
    ):
        super().__init__(parent)
        self.title(title)
        self.resizable(False, False)
        self.result: str | None = None
        self._targets = targets
        self.transient(parent)

        frame = ctk.CTkFrame(self)
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(frame, text=title, font=("TkDefaultFont", 13, "bold")).pack(
            anchor="w", pady=(0, 8)
        )
        ctk.CTkLabel(frame, text=prompt, wraplength=380, justify="left", anchor="w").pack(
            fill="x", pady=(0, 6)
        )
        self._combo = ctk.CTkComboBox(
            frame,
            values=[label for label, _tool_id in targets],
            state="readonly",
            width=380,
        )
        self._combo.set(targets[0][0])
        self._combo.pack(fill="x", pady=(0, 10))
        if workspace:
            ctk.CTkLabel(
                frame,
                text=_("copy.workspace_note", path=workspace),
                wraplength=380,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(0, 14))
        else:
            ctk.CTkFrame(frame, height=4, fg_color="transparent").pack(fill="x", pady=(0, 10))

        button_row = ctk.CTkFrame(frame, fg_color="transparent")
        button_row.pack(fill="x")
        ctk.CTkButton(
            button_row,
            text=_("dialog.cancel"),
            width=100,
            fg_color="transparent",
            border_width=2,
            border_color="#008F11",
            text_color="#00FF00",
            hover_color="#003B00",
            command=self._finish_cancel,
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            button_row, text=_("copy.confirm"), width=100, command=self._finish_ok
        ).pack(side="right")
        self.bind("<Return>", lambda _e: self._finish_ok())
        self.bind("<Escape>", lambda _e: self._finish_cancel())

        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_width()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()

    def _finish_ok(self) -> None:
        selected = self._combo.get()
        for label, tool_id in self._targets:
            if label == selected:
                self.result = tool_id
                break
        self.destroy()

    def _finish_cancel(self) -> None:
        self.result = None
        self.destroy()


def ask_copy_target(
    parent,
    title: str,
    prompt: str,
    workspace: str,
    targets: list[tuple[str, str]],
) -> str | None:
    """Pick the target tool_id for copying; returns None on Cancel/Escape."""
    if not targets:
        raise ValueError("no copy targets")
    dialog = _CopyDialog(parent, title, prompt, workspace, targets)
    parent.wait_window(dialog)
    return dialog.result
