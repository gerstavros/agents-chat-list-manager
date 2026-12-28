from __future__ import annotations

import sys
import tkinter as tk
from datetime import datetime, timezone
from tkinter import ttk

import customtkinter as ctk

from ..i18n import _
from ..models import ConversationMeta
from ._ctk_theme import TREEVIEW_STYLE, apply_ttk_theme
from .icons import Tooltip, gear_icon, refresh_icon, trash_icon
from .menus import ContextMenu

_COLUMNS = ("tool", "project", "title", "updated", "messages")


class ConversationListPanel(ctk.CTkFrame):
    def __init__(
        self, parent, on_select, on_delete, on_export, on_refresh, on_settings,
        on_rename, supports_rename, on_copy, on_open,
    ):
        super().__init__(parent)
        self._on_select = on_select
        self._on_delete = on_delete
        self._on_export = on_export
        self._on_refresh = on_refresh
        self._on_settings = on_settings
        self._on_rename = on_rename
        self._supports_rename = supports_rename
        self._on_copy = on_copy
        self._on_open = on_open

        self._all: list[ConversationMeta] = []
        self._filtered: list[ConversationMeta] = []
        self._meta_by_iid: dict[str, ConversationMeta] = {}
        self._tool_display_to_id: dict[str, str] = {}
        self._sort_col = "updated"
        self._sort_desc = True

        self._build_widgets()

    def _build_widgets(self) -> None:
        toolbar = ctk.CTkFrame(self)
        toolbar.pack(fill="x", padx=8, pady=(8, 4))

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_args: self._apply_filters())
        search_entry = ctk.CTkEntry(
            toolbar,
            textvariable=self.search_var,
            width=180,
            placeholder_text=_("toolbar.search_placeholder"),
        )
        search_entry.pack(side="left", padx=(0, 6))

        self.tool_var = tk.StringVar(value=_("toolbar.tool_all"))
        self.tool_combo = ctk.CTkComboBox(
            toolbar,
            variable=self.tool_var,
            state="readonly",
            width=170,
            values=[_("toolbar.tool_all")],
            command=lambda _choice: self._apply_filters(),
        )
        self.tool_combo.pack(side="left", padx=6)

        self.date_var = tk.StringVar(value=_("toolbar.date_all"))
        self.date_combo = ctk.CTkComboBox(
            toolbar,
            variable=self.date_var,
            state="readonly",
            width=140,
            values=[_("toolbar.date_all"), _("toolbar.date_7d"), _("toolbar.date_30d")],
            command=lambda _choice: self._apply_filters(),
        )
        self.date_combo.pack(side="left", padx=6)

        refresh_btn = ctk.CTkButton(
            toolbar, image=refresh_icon(), text="", width=38, command=self._on_refresh
        )
        refresh_btn.pack(side="left", padx=4)
        Tooltip(refresh_btn, _("toolbar.refresh"))

        delete_btn = ctk.CTkButton(
            toolbar, image=trash_icon(), text="", width=38, command=self._handle_delete
        )
        delete_btn.pack(side="left", padx=4)
        Tooltip(delete_btn, _("toolbar.delete"))

        ctk.CTkButton(toolbar, text=_("toolbar.export"), width=90, command=self._handle_export).pack(
            side="left", padx=4
        )
        settings_btn = ctk.CTkButton(
            toolbar, image=gear_icon(), text="", width=38, command=self._on_settings
        )
        settings_btn.pack(side="left", padx=4)
        Tooltip(settings_btn, _("toolbar.settings"))

        # CustomTkinter has no table widget; keep ttk.Treeview, styled to match.
        # A CTkScrollbar (themed, follows appearance switches) drives its yview.
        table_frame = ctk.CTkFrame(self, fg_color="transparent")
        table_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.tree = ttk.Treeview(table_frame, columns=_COLUMNS, show="headings", selectmode="extended")
        self.tree.configure(style=TREEVIEW_STYLE)
        apply_ttk_theme(self)
        for col in _COLUMNS:
            self.tree.heading(
                col,
                text=_(f"column.{col}"),
                command=lambda c=col: self._sort_by(c),
            )
            width = 90 if col in ("tool", "updated", "messages") else 220
            self.tree.column(col, width=width, anchor="w")
        self.tree_scrollbar = ctk.CTkScrollbar(table_frame, command=self.tree.yview)
        self.tree_scrollbar.pack(side="right", fill="y", padx=(4, 0))
        self.tree.configure(yscrollcommand=self.tree_scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._handle_select)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<F2>", lambda _e: self._handle_rename())
        # Mouse-wheel scrolling over the table (Windows/macOS + X11 Button-4/5).
        self.tree.bind("<MouseWheel>", self._on_mousewheel)
        self.tree.bind("<Button-4>", self._on_mousewheel)
        self.tree.bind("<Button-5>", self._on_mousewheel)
        self._build_context_menu()

    def _on_mousewheel(self, event):
        num = getattr(event, "num", None)
        if num == 4:
            step = -1
        elif num == 5:
            step = 1
        else:
            delta = getattr(event, "delta", 0)
            if delta == 0:
                return "break"
            step = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
        self.tree.yview_scroll(step, "units")
        return "break"

    def _on_double_click(self, event) -> None:
        row = self.tree.identify_row(event.y)
        if not row:
            return
        if self.tree.identify_region(event.x, event.y) not in ("cell", "tree"):
            return
        meta = self._meta_by_iid.get(row)
        if meta is not None:
            self._on_open(meta)

    def _build_context_menu(self) -> None:
        """Right-click menu on the conversation table (Rename / Delete / Export).
        Custom CTk popup — see app/ui/menus.py. Bound to ButtonPress so
        releasing the button never activates an item."""
        self._context_menu: ContextMenu | None = None
        self.tree.bind("<ButtonPress-3>", self._on_context_menu)
        if sys.platform == "darwin":
            self.tree.bind("<ButtonPress-2>", self._on_context_menu)

    def _on_context_menu(self, event) -> None:
        row = self.tree.identify_row(event.y)
        if not row:
            return
        # Right-click selects the row under the cursor if it is not part of the
        # current selection (standard UX); a right-click on an already-selected
        # row keeps a multi-selection intact for Delete.
        selection = self.tree.selection()
        if row not in selection:
            self.tree.selection_set(row)
        self.tree.focus(row)
        self._on_select(self.get_selected())
        self._open_context_menu(event.x_root, event.y_root)

    def _open_context_menu(self, x: int, y: int) -> None:
        if self._context_menu is not None:
            self._context_menu.close()
        items = []
        metas = self.get_selected_metas()
        if metas and all(self._supports_rename(meta) for meta in metas):
            items.append((_("toolbar.rename"), self._handle_rename))
        items.append((_("toolbar.copy_to_other"), self._handle_copy))
        items.extend(
            [
                (_("toolbar.delete"), self._handle_delete),
                (_("toolbar.export"), self._handle_export),
            ]
        )
        menu = ContextMenu(self, items)
        self._context_menu = menu
        menu.show(x, y)

    def set_tool_options(self, display_to_id: dict[str, str]) -> None:
        self._tool_display_to_id = display_to_id
        all_label = _("toolbar.tool_all")
        self.tool_combo.configure(values=[all_label] + list(display_to_id.keys()))
        self.tool_var.set(all_label)

    def set_data(self, convs: list[ConversationMeta]) -> None:
        self._all = convs
        self._apply_filters()

    def update_conversation(self, updated: ConversationMeta) -> None:
        """Replace one conversation's metadata in-place and re-render at once."""
        self.update_conversations([updated])

    def update_conversations(self, updated_list: list[ConversationMeta]) -> None:
        """Replace several conversations' metadata in-place and re-render once.

        Used after local edits (rename) so rows reflect the new titles
        immediately, without waiting for a full background rescan of every
        adapter (which can take several seconds on large histories).
        """
        by_iid = {conv.iid: conv for conv in updated_list}
        self._all = [by_iid.get(c.iid, c) for c in self._all]
        self._apply_filters()

    def add_conversation(self, created: ConversationMeta) -> None:
        self.add_conversations([created])

    def add_conversations(self, created_list: list[ConversationMeta]) -> None:
        """Append newly-created conversations (e.g. after a copy) immediately."""
        if not created_list:
            return
        new_ids = {conv.iid for conv in created_list}
        self._all = [c for c in self._all if c.iid not in new_ids]
        self._all.extend(created_list)
        self._apply_filters()
        last = created_list[-1]
        if last.iid in self._meta_by_iid:
            self.tree.selection_set(last.iid)
            self.tree.focus(last.iid)
            self.tree.see(last.iid)

    def get_selected_metas(self) -> list[ConversationMeta]:
        return [
            self._meta_by_iid[iid]
            for iid in self.tree.selection()
            if iid in self._meta_by_iid
        ]

    def get_selected(self) -> ConversationMeta | None:
        selection = self.tree.selection()
        if not selection:
            return None
        focused = self.tree.focus()
        iid = focused if focused in selection else selection[0]
        return self._meta_by_iid.get(iid)

    def remove_conversations(self, removed: list[ConversationMeta]) -> None:
        ids = {meta.iid for meta in removed}
        self._all = [conv for conv in self._all if conv.iid not in ids]
        self._apply_filters()

    def conversation_count(self) -> int:
        return len(self._all)

    def get_conversation(self, iid: str) -> ConversationMeta | None:
        for conv in self._all:
            if conv.iid == iid:
                return conv
        return None

    def _apply_filters(self) -> None:
        query = self.search_var.get().strip().lower()
        selected_tool_label = self.tool_var.get()
        tool_id = self._tool_display_to_id.get(selected_tool_label)
        date_choice = self.date_var.get()
        now = datetime.now(timezone.utc)

        filtered = []
        for conv in self._all:
            if tool_id and conv.tool_id != tool_id:
                continue
            if query and query not in conv.title.lower() and query not in conv.project_path.lower():
                continue
            if date_choice == _("toolbar.date_7d") and not self._within_days(conv.updated_at, 7, now):
                continue
            if date_choice == _("toolbar.date_30d") and not self._within_days(conv.updated_at, 30, now):
                continue
            filtered.append(conv)
        self._filtered = filtered
        self._sort_and_render()

    @staticmethod
    def _within_days(dt: datetime | None, days: int, now: datetime) -> bool:
        if dt is None:
            return False
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (now - dt).days <= days

    def _sort_and_render(self) -> None:
        min_dt = datetime.min.replace(tzinfo=timezone.utc)
        key_funcs = {
            "tool": lambda c: c.tool_id,
            "project": lambda c: c.project_path.lower(),
            "title": lambda c: c.title.lower(),
            "updated": lambda c: c.updated_at or min_dt,
            "messages": lambda c: c.message_count,
        }
        keyfunc = key_funcs.get(self._sort_col, key_funcs["updated"])
        items = sorted(self._filtered, key=keyfunc, reverse=self._sort_desc)

        selected_iids = tuple(self.tree.selection())
        focused_iid = self.tree.focus()

        self.tree.delete(*self.tree.get_children())
        self._meta_by_iid.clear()
        for conv in items:
            display_tool = _(f"tool.{conv.tool_id}")
            updated_str = conv.updated_at.strftime("%Y-%m-%d %H:%M") if conv.updated_at else ""
            self.tree.insert(
                "", "end", iid=conv.iid,
                values=(display_tool, conv.project_path, conv.title, updated_str, conv.message_count),
            )
            self._meta_by_iid[conv.iid] = conv

        keep = [iid for iid in selected_iids if iid in self._meta_by_iid]
        if keep:
            self.tree.selection_set(*keep)
            self.tree.focus(focused_iid if focused_iid in keep else keep[0])

    def _sort_by(self, col: str) -> None:
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = True
        self._sort_and_render()

    def _handle_select(self, _event) -> None:
        self._on_select(self.get_selected())

    def _handle_delete(self) -> None:
        metas = self.get_selected_metas()
        if metas:
            self._on_delete(metas)

    def _handle_export(self) -> None:
        metas = self.get_selected_metas()
        if metas:
            self._on_export(metas)

    def _handle_rename(self) -> None:
        metas = self.get_selected_metas()
        if metas and all(self._supports_rename(meta) for meta in metas):
            self._on_rename(metas)

    def _handle_copy(self) -> None:
        metas = self.get_selected_metas()
        if metas:
            self._on_copy(metas)
