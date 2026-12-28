from __future__ import annotations

import queue
import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk

import customtkinter as ctk

from .. import i18n
from ..config import AppConfig
from ..export import export_conversation
from ..launcher import open_conversation
from .dialogs import ask_copy_target, ask_text, ask_yes_no, show_error, show_info
from ..i18n import _
from ..models import ConversationMeta
from ..registry import build_adapters
from ..service import ConversationService
from ._ctk_theme import apply_paned_theme, apply_ttk_theme
from .conversation_list import ConversationListPanel
from .settings_dialog import SettingsDialog
from .transcript_view import TranscriptViewPanel


class MainWindow:
    def __init__(self, root: ctk.CTk, config: AppConfig):
        self.root = root
        self.config = config
        self.service = ConversationService(build_adapters(config))
        self._queue: "queue.Queue" = queue.Queue()

        self._build_widgets()
        self._start_queue_polling()
        self.refresh()

    def _build_widgets(self) -> None:
        self.root.title(_("app.title"))
        self.root.geometry("1100x650")

        # No menubar: settings live in the toolbar (gear button next to Export).

        # CustomTkinter has no paned window either; keep ttk's, styled to match.
        paned = ttk.PanedWindow(self.root, orient="horizontal")
        self._paned = paned
        apply_paned_theme(paned)
        paned.pack(fill="both", expand=True)

        self.list_panel = ConversationListPanel(
            paned,
            on_select=self.on_select,
            on_delete=self.on_delete_request,
            on_export=self.on_export_request,
            on_refresh=self.refresh,
            on_settings=self.open_settings,
            on_rename=self.on_rename_request,
            supports_rename=self._supports_rename,
            on_copy=self.on_copy_request,
            on_open=self.on_open_request,
        )
        self.transcript_panel = TranscriptViewPanel(paned)
        paned.add(self.list_panel, weight=1)
        paned.add(self.transcript_panel, weight=2)

        # Footer: status on the left, author link on the right. Color pairs
        # are (light, dark) tuples so CTk re-renders them automatically when
        # the appearance mode changes.
        footer = ctk.CTkFrame(self.root, fg_color="transparent")
        footer.pack(fill="x", side="bottom")

        self.status_label = ctk.CTkLabel(footer, text=_("status.scanning"), anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True, padx=8, pady=4)

        self.footer_link = ctk.CTkButton(
            footer,
            text=_("footer.created_by"),
            fg_color="transparent",
            hover_color=("#FFF3D6", "#003B00"),
            text_color=("#3E6B1F", "#00FF00"),
            anchor="e",
            height=24,
            cursor="hand2",
            command=lambda: webbrowser.open("https://gerstavros.com"),
        )
        self.footer_link.pack(side="right", padx=8, pady=2)

        self._refresh_tool_options()

    def _refresh_tool_options(self) -> None:
        display_to_id = {_(a.display_name_key): a.tool_id for a in self.service.adapters()}
        self.list_panel.set_tool_options(display_to_id)

    def _start_queue_polling(self) -> None:
        def poll() -> None:
            try:
                while True:
                    kind, payload = self._queue.get_nowait()
                    if kind == "conversations":
                        self.list_panel.set_data(payload)
                        self.status_label.configure(text=_("status.loaded", count=len(payload)))
                    elif kind == "messages":
                        meta, messages = payload
                        # Prefer the current list metadata: a rename that lands
                        # while a transcript is still loading must not restore
                        # the old title in the viewer header.
                        current = self.list_panel.get_conversation(meta.iid) or meta
                        self.transcript_panel.show_messages(current, messages)
            except queue.Empty:
                pass
            self.root.after(100, poll)

        self.root.after(100, poll)

    def refresh(self) -> None:
        self.status_label.configure(text=_("status.scanning"))
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self) -> None:
        convs = self.service.list_all()
        self._queue.put(("conversations", convs))

    def on_select(self, meta: ConversationMeta | None) -> None:
        if meta is None:
            self.transcript_panel.clear()
            return
        self.transcript_panel.show_loading()
        threading.Thread(target=self._load_worker, args=(meta,), daemon=True).start()

    def _load_worker(self, meta: ConversationMeta) -> None:
        messages = self.service.load(meta)
        self._queue.put(("messages", (meta, messages)))

    def on_delete_request(self, metas: list[ConversationMeta]) -> None:
        if not metas:
            return
        if len(metas) == 1:
            if not ask_yes_no(
                self.root,
                _("confirm.delete_title"),
                _("confirm.delete_message", title=metas[0].title),
            ):
                return
        else:
            lines = [f"• {meta.title[:100]}" for meta in metas[:10]]
            if len(metas) > 10:
                lines.append(f"… +{len(metas) - 10}")
            if not ask_yes_no(
                self.root,
                _("confirm.delete_multiple_title"),
                _("confirm.delete_multiple_message", count=len(metas), titles="\n".join(lines)),
            ):
                return
        deleted: list[ConversationMeta] = []
        errors: list[tuple[ConversationMeta, OSError]] = []
        for meta in metas:
            try:
                self.service.delete(meta)
            except OSError as exc:
                errors.append((meta, exc))
            else:
                deleted.append(meta)
        if deleted:
            self.list_panel.remove_conversations(deleted)
            self.transcript_panel.clear()
            self.status_label.configure(
                text=_("status.loaded", count=self.list_panel.conversation_count())
            )
        if errors:
            details = "\n".join(f"{meta.title}: {exc}" for meta, exc in errors)
            show_error(
                self.root, _("error.delete_title"), _("error.delete_message", error=details)
            )

    def _supports_rename(self, meta: ConversationMeta) -> bool:
        return self.service.supports_rename(meta)

    def on_open_request(self, meta: ConversationMeta) -> None:
        try:
            open_conversation(meta)
        except (OSError, ValueError) as exc:
            show_error(
                self.root, _("error.open_title"), _("error.open_message", error=str(exc))
            )

    def on_rename_request(self, metas: list[ConversationMeta]) -> None:
        if not metas:
            return
        if len(metas) == 1:
            prompt = _("rename.prompt")
            initial = metas[0].title
        else:
            prompt = _("rename.prompt_multiple", count=len(metas))
            initial = ""
        new_title = ask_text(self.root, _("rename.title"), prompt, initial=initial)
        if new_title is None:
            return
        new_title = new_title.strip()
        if not new_title:
            return
        updated_list: list[ConversationMeta] = []
        errors: list[tuple[ConversationMeta, Exception]] = []
        for meta in metas:
            if new_title == meta.title:
                continue
            try:
                updated_list.append(self.service.rename(meta, new_title))
            except (OSError, ValueError) as exc:
                errors.append((meta, exc))
        if updated_list:
            # Only titles changed: patch the list rows and transcript header
            # immediately instead of triggering a slow full rescan (and reload).
            self.list_panel.update_conversations(updated_list)
            for updated in updated_list:
                self.transcript_panel.update_title(updated)
        if errors:
            details = "\n".join(f"{meta.title}: {exc}" for meta, exc in errors)
            show_error(
                self.root,
                _("error.rename_title"),
                _("error.rename_message", error=details),
            )

    def on_copy_request(self, metas: list[ConversationMeta]) -> None:
        if not metas:
            return
        targets: list[tuple[str, str]] = []
        for adapter in self.service.import_targets():
            if all(meta.tool_id == adapter.tool_id for meta in metas):
                continue
            targets.append((_(adapter.display_name_key), adapter.tool_id))
        if not targets:
            show_error(self.root, _("error.copy_title"), _("copy.no_targets"))
            return
        if len(metas) == 1:
            prompt = _("copy.prompt", title=metas[0].title)
        else:
            prompt = _("copy.prompt_multiple", count=len(metas))
        project_paths = {meta.project_path for meta in metas}
        if len(project_paths) == 1 and next(iter(project_paths)):
            note = _("copy.workspace_note", path=next(iter(project_paths)))
        else:
            note = _("copy.workspace_note_multiple")
        target_tool = ask_copy_target(
            self.root, _("copy.title"), prompt, note, targets
        )
        if target_tool is None:
            return
        created: list[ConversationMeta] = []
        errors: list[tuple[ConversationMeta, Exception]] = []
        for meta in metas:
            if meta.tool_id == target_tool:
                continue
            try:
                created.append(self.service.convert(meta, target_tool))
            except (OSError, ValueError) as exc:
                errors.append((meta, exc))
        target_label = next(label for label, tool_id in targets if tool_id == target_tool)
        if created:
            self.list_panel.add_conversations(created)
            self.on_select(created[-1])
            if len(created) == 1:
                self.status_label.configure(
                    text=_("status.copied", tool=target_label, title=created[0].title)
                )
            else:
                self.status_label.configure(
                    text=_("status.copied_multiple", count=len(created), tool=target_label)
                )
        if errors:
            details = "\n".join(f"{meta.title}: {exc}" for meta, exc in errors)
            show_error(
                self.root, _("error.copy_title"), _("error.copy_message", error=details)
            )

    @staticmethod
    def _safe_export_name(title: str) -> str:
        return (
            "".join(c if c.isalnum() or c in " -_" else "_" for c in title)[:40].strip()
            or "conversation"
        )

    @staticmethod
    def _unique_export_path(directory: Path, stem: str, suffix: str = ".md") -> Path:
        candidate = directory / f"{stem}{suffix}"
        counter = 2
        while candidate.exists():
            candidate = directory / f"{stem}-{counter}{suffix}"
            counter += 1
        return candidate

    def on_export_request(self, metas: list[ConversationMeta]) -> None:
        if not metas:
            return
        jobs: list[tuple[ConversationMeta, Path, str]] = []
        if len(metas) == 1:
            meta = metas[0]
            path_str = filedialog.asksaveasfilename(
                parent=self.root,
                title=_("export.dialog_title"),
                defaultextension=".md",
                filetypes=[(_("export.filetype_markdown"), "*.md"), (_("export.filetype_text"), "*.txt")],
                initialfile=f"{self._safe_export_name(meta.title)}.md",
            )
            if not path_str:
                return
            path = Path(path_str)
            fmt = "markdown" if path.suffix.lower() == ".md" else "text"
            jobs.append((meta, path, fmt))
        else:
            dir_str = filedialog.askdirectory(
                parent=self.root, title=_("export.directory_dialog_title")
            )
            if not dir_str:
                return
            directory = Path(dir_str)
            for meta in metas:
                path = self._unique_export_path(
                    directory, self._safe_export_name(meta.title), ".md"
                )
                jobs.append((meta, path, "markdown"))
        exported: list[Path] = []
        errors: list[tuple[ConversationMeta, OSError]] = []
        for meta, path, fmt in jobs:
            try:
                messages = self.service.load(meta)
                export_conversation(meta, messages, path, fmt)
            except OSError as exc:
                errors.append((meta, exc))
            else:
                exported.append(path)
        if errors:
            details = "\n".join(f"{meta.title}: {exc}" for meta, exc in errors)
            show_error(
                self.root, _("error.export_title"), _("error.export_message", error=details)
            )
        if exported:
            if len(exported) == 1:
                show_info(
                    self.root,
                    _("export.success_title"),
                    _("export.success_message", path=str(exported[0])),
                )
            else:
                show_info(
                    self.root,
                    _("export.success_multiple_title"),
                    _("export.success_multiple_message", count=len(exported), path=str(exported[0].parent)),
                )

    def open_settings(self) -> None:
        SettingsDialog(self.root, self.config, on_save=self._on_settings_saved)

    def _on_settings_saved(self) -> None:
        i18n.load_locale(self.config.language)
        # Appearance switch: CTk widgets restyle automatically, but the ttk
        # leftovers (Treeview/PanedWindow) and the transcript role tags need a
        # manual re-apply against the new palette.
        ctk.set_appearance_mode(self.config.appearance)
        apply_ttk_theme(self.root)
        apply_paned_theme(self._paned)
        self.transcript_panel.apply_appearance(self.config.appearance)
        self.service = ConversationService(build_adapters(self.config))
        self._refresh_tool_options()
        self.refresh()
