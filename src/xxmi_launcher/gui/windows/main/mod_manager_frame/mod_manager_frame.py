import logging
import tkinter

from customtkinter import CTkButton, CTkCheckBox, CTkEntry, CTkFrame, CTkLabel

import core.config_manager as Config
import core.event_manager as Events

from core.locale_manager import L
from core.mod_config import CHARACTER_ALIASES, ModConfigManager, SUPPORTED_IMPORTERS

from gui.classes.containers import UIFrame, UIScrollableFrame
from gui.classes.widgets import UIImageButton

log = logging.getLogger(__name__)


class ModManagerFrame(UIFrame):
    def __init__(self, master, canvas):
        super().__init__(master=master, canvas=canvas)

        self.set_background_image(
            width=940,
            height=560,
            x=master.master.cfg.width / 2,
            y=master.master.cfg.height / 2,
            anchor='c',
            fg_color='#1f2024',
            border_color='gray',
            border_radius=20,
            border_width=1,
            brightness=1.0,
            opacity=1.0,
            dim_opacity=0.5,
            secondary_fill_color="#24252a",
            split=0.25,
            split_direction="vertical",
        )
        self.background_image.bind('<Button-1>', self._handle_button_press)

        self.close_button = self.put(ModManagerCloseButton(self, command=self.request_close))

        self.config_manager: ModConfigManager | None = None
        self._ui_built = False
        self._row_widgets: list = []
        self._check_vars: dict[str, tkinter.BooleanVar] = {}
        self._collapsed_groups: set[str] = set()
        self._group_headers: dict[str, CTkButton] = {}
        self._dirty = False
        self._confirm_discard = False
        self._confirm_refresh = False

        self.hide()

        self.subscribe(Events.Application.OpenModManager, self.handle_open_mod_manager)
        self.subscribe(Events.Application.CloseModManager, self.handle_close_mod_manager)

    # region Events and toggles

    def handle_open_mod_manager(self, event=None):
        importer_id = Config.Launcher.active_importer
        if importer_id not in SUPPORTED_IMPORTERS:
            Events.Call(Events.Application.ShowInfo(
                modal=True,
                title=L('mod_manager_title', 'Character Mod Manager'),
                message=L('mod_manager_unsupported_importer',
                          'Character Mod Manager currently supports ZZMI only (current: {importer}).').format(
                    importer=importer_id,
                ),
            ))
            return

        self._build_ui()
        if not self.is_hidden:
            # Do not rescan when the panel is already open, to avoid discarding unsaved changes on repeated hotkey triggers
            self.show()
            return
        # Match SettingsFrame placement so the content body does not cover the top-right close button
        self.place(x=175, y=122)
        self.show()
        self.open_and_refresh()

    def handle_close_mod_manager(self, event=None):
        self._dirty = False
        self._confirm_discard = False
        self._confirm_refresh = False
        self.hide()

    def request_close(self):
        if self._dirty and not self._confirm_discard:
            self._confirm_discard = True
            self._set_status(
                L('mod_manager_unsaved_close_hint',
                  'Unsaved changes: click Close again to discard, or Save first.'),
                '#e0a020',
            )
            return
        Events.Fire(Events.Application.CloseModManager())

    def _show(self):
        super()._show()
        if self.close_button is not None:
            self.close_button.show()

    def _hide(self):
        super()._hide()
        if self.close_button is not None:
            self.close_button.hide()

    def _handle_button_press(self, event):
        self.winfo_toplevel().begin_window_drag(event)

    # endregion

    # region UI construction

    def _build_ui(self):
        if self._ui_built:
            return
        self._ui_built = True

        self.configure(width=900, height=500, fg_color='transparent')
        self.grid_propagate(False)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = CTkFrame(self, fg_color='transparent')
        header.grid(row=0, column=0, sticky='ew', padx=18, pady=(14, 4))
        header.grid_columnconfigure(0, weight=1)

        self.title_label = CTkLabel(
            header,
            text=L('mod_manager_title', 'Character Mod Manager'),
            font=('Microsoft YaHei', 20, 'bold'),
            text_color='#ffffff',
            anchor='w',
            justify='left',
        )
        self.title_label.grid(row=0, column=0, sticky='w')

        self.subtitle_label = CTkLabel(
            header,
            text='',
            font=('Microsoft YaHei', 12),
            text_color='#9aa4b2',
            anchor='w',
            justify='left',
        )
        self.subtitle_label.grid(row=1, column=0, sticky='w', pady=(2, 0))

        self.stats_label = CTkLabel(
            header,
            text='',
            font=('Microsoft YaHei', 12),
            text_color='#9aa4b2',
            anchor='w',
            justify='left',
        )
        self.stats_label.grid(row=2, column=0, sticky='w')

        self.refresh_button = CTkButton(
            header,
            text=L('mod_manager_refresh_button', 'Refresh'),
            command=self.handle_refresh,
            width=88,
            height=32,
            font=('Microsoft YaHei', 13),
            fg_color='#2f6fb3',
            hover_color='#3a82cc',
            text_color='#ffffff',
        )
        self.refresh_button.grid(row=0, column=1, rowspan=2, sticky='e')

        self._search_var = tkinter.StringVar(master=self, value='')
        self.search_entry = CTkEntry(
            header,
            textvariable=self._search_var,
            placeholder_text=L('mod_manager_search_placeholder', 'Search character / mod...'),
            width=190,
            height=28,
            font=('Microsoft YaHei', 12),
            fg_color='#24252a',
            border_color='#3a3d44',
            text_color='#e6e6e6',
            placeholder_text_color='#7f8794',
        )
        self.search_entry.grid(row=2, column=1, sticky='e', pady=(4, 0))
        self._search_var.trace_add('write', self._handle_search_changed)

        self.scroll = UIScrollableFrame(
            self,
            height=350,
            corner_radius=10,
            fg_color='#24252a',
            border_width=0,
            scroll_speed=4.0,
            fix_grid=True,
        )
        self.scroll.grid(row=1, column=0, padx=18, pady=8, sticky='nsew')
        self.scroll.grid_columnconfigure(0, weight=1)

        footer = CTkFrame(self, fg_color='transparent')
        footer.grid(row=2, column=0, sticky='ew', padx=18, pady=(4, 14))
        footer.grid_columnconfigure(0, weight=1)

        self.status_label = CTkLabel(
            footer,
            text='',
            font=('Microsoft YaHei', 12),
            text_color='#9aa4b2',
            anchor='w',
            justify='left',
            wraplength=480,
        )
        self.status_label.grid(row=0, column=0, sticky='w')

        self.disable_all_button = CTkButton(
            footer,
            text=L('mod_manager_disable_all_button', 'Disable All'),
            command=self.handle_disable_all,
            width=90,
            height=34,
            font=('Microsoft YaHei', 13),
            fg_color='#3a3d44',
            hover_color='#4a4e57',
            text_color='#ffffff',
        )
        self.disable_all_button.grid(row=0, column=1, padx=(8, 0))

        self.save_button = CTkButton(
            footer,
            text=L('mod_manager_save_button', 'Save'),
            command=self.handle_save,
            width=100,
            height=34,
            font=('Microsoft YaHei', 13, 'bold'),
            fg_color='#2f6fb3',
            hover_color='#3a82cc',
            text_color='#ffffff',
        )
        self.save_button.grid(row=0, column=2, padx=(8, 0))

        self.close_panel_button = CTkButton(
            footer,
            text=L('mod_manager_close_button', 'Close'),
            command=self.request_close,
            width=90,
            height=34,
            font=('Microsoft YaHei', 13),
            fg_color='#3a3d44',
            hover_color='#4a4e57',
            text_color='#ffffff',
        )
        self.close_panel_button.grid(row=0, column=3, padx=(8, 0))

    # endregion

    # region Refresh and data display

    def open_and_refresh(self):
        importer_id = Config.Launcher.active_importer
        importer_path = Config.Active.Importer.importer_path
        mods_path = importer_path / 'Mods'
        self.config_manager = ModConfigManager(
            importer_id=importer_id,
            mods_path=mods_path,
            d3dx_ini_path=importer_path / 'd3dx.ini',
        )
        self._refresh()

    def handle_refresh(self):
        if self._dirty and not self._confirm_refresh:
            self._confirm_refresh = True
            self._set_status(
                L('mod_manager_unsaved_refresh_hint',
                  'Unsaved changes: click Refresh again to discard and reload.'),
                '#e0a020',
            )
            return
        self._refresh()

    def _refresh(self):
        if self.config_manager is None:
            return
        self._dirty = False
        self._confirm_discard = False
        self._confirm_refresh = False
        mods_path = self.config_manager.mods_path
        self.subtitle_label.configure(text=L(
            'mod_manager_subtitle',
            'Importer: {importer}    Mods path: {mods_path}',
        ).format(
            importer=self.config_manager.importer_id,
            mods_path=str(mods_path),
        ))

        if not mods_path.is_dir():
            self.config_manager.entries = []
            self.stats_label.configure(text=L('mod_manager_stats', '{characters} characters / {mods} mods').format(
                characters=0, mods=0,
            ))
            self._rebuild_rows(placeholder=L(
                'mod_manager_mods_folder_missing',
                'Mods folder not found: {mods_path}',
            ).format(mods_path=str(mods_path)))
            self.save_button.configure(state='disabled')
            self._set_status('', '#9aa4b2')
            return

        self.save_button.configure(state='normal')
        self.config_manager.scan()
        self._update_header()
        self._rebuild_rows()
        self._set_status('', '#9aa4b2')
        if not self.config_manager.entries:
            self.save_button.configure(state='disabled')

    def _update_header(self):
        entries = self.config_manager.entries
        characters = {e.character for e in entries if e.character_recognized}
        if any(not e.character_recognized for e in entries):
            characters.add('')
        self.stats_label.configure(text=L('mod_manager_stats', '{characters} characters / {mods} mods').format(
            characters=len(characters),
            mods=len(entries),
        ))

    def _rebuild_rows(self, placeholder: str = ''):
        for widget in self._row_widgets:
            try:
                widget.destroy()
            except Exception:
                pass
        self._row_widgets.clear()
        self._check_vars = {}
        self._group_headers = {}

        if placeholder:
            label = CTkLabel(
                self.scroll,
                text=placeholder,
                font=('Microsoft YaHei', 13),
                text_color='#e0a020',
                anchor='w',
                justify='left',
            )
            label.grid(row=0, column=0, padx=12, pady=20, sticky='w')
            self._row_widgets.append(label)
            return

        entries = self.config_manager.entries
        if not entries:
            label = CTkLabel(
                self.scroll,
                text=L('mod_manager_empty', 'No mods detected in the Mods folder.'),
                font=('Microsoft YaHei', 13),
                text_color='#9aa4b2',
                anchor='w',
                justify='left',
            )
            label.grid(row=0, column=0, padx=12, pady=20, sticky='w')
            self._row_widgets.append(label)
            return

        query = self._search_var.get().strip().casefold() if hasattr(self, '_search_var') else ''
        if query:
            unknown_label = L('mod_manager_unknown_character', 'Unrecognized character').casefold()
            entries = [
                e for e in entries
                if query in e.name.casefold()
                or query in (e.character or '').casefold()
                or (not e.character_recognized and query in unknown_label)
            ]
            if not entries:
                label = CTkLabel(
                    self.scroll,
                    text=L('mod_manager_no_matches', 'No matching mods.'),
                    font=('Microsoft YaHei', 13),
                    text_color='#9aa4b2',
                    anchor='w',
                    justify='left',
                )
                label.grid(row=0, column=0, padx=12, pady=20, sticky='w')
                self._row_widgets.append(label)
                return

        groups: dict[str, list] = {}
        order: list[str] = []
        for entry in entries:
            group_key = entry.character if entry.character_recognized else ''
            if group_key not in groups:
                groups[group_key] = []
                order.append(group_key)
            groups[group_key].append(entry)

        row = 0
        for group_key in order:
            mods = groups[group_key]
            display_name = group_key or L('mod_manager_unknown_character', 'Unrecognized character')
            # Auto-expand matching groups while filtering so results are not hidden by collapse
            collapsed = (group_key in self._collapsed_groups) and not query
            arrow = '▶' if collapsed else '▼'
            header = CTkButton(
                self.scroll,
                text=f'{arrow} {display_name} ({len(mods)})',
                command=lambda g=group_key: self._toggle_group(g),
                font=('Microsoft YaHei', 14, 'bold'),
                fg_color='transparent',
                hover_color='#2f3238',
                text_color='#ffffff',
                anchor='w',
                width=260,
                height=28,
                corner_radius=6,
                border_width=0,
            )
            header.grid(row=row, column=0, padx=6, pady=(8, 2), sticky='w')
            self._row_widgets.append(header)
            self._group_headers[group_key] = header
            row += 1

            if collapsed:
                continue

            for entry in mods:
                row_frame = CTkFrame(self.scroll, width=780, height=28, fg_color='transparent')
                row_frame.grid(row=row, column=0, padx=10, pady=0, sticky='w')
                row_frame.grid_propagate(False)
                row_frame.grid_columnconfigure(0, weight=1)

                var = tkinter.BooleanVar(master=self, value=entry.enabled)
                self._check_vars[entry.key] = var
                checkbox = CTkCheckBox(
                    row_frame,
                    text=entry.name,
                    variable=var,
                    onvalue=True,
                    offvalue=False,
                    command=lambda e=entry, v=var: self._handle_toggle(e, v),
                    font=('Microsoft YaHei', 13),
                    text_color='#e6e6e6',
                    fg_color='#2f6fb3',
                    hover_color='#3a82cc',
                    border_color='#8a93a3',
                    checkmark_color='#ffffff',
                    bg_color='#24252a',
                    checkbox_width=20,
                    checkbox_height=20,
                    corner_radius=4,
                    border_width=2,
                )
                checkbox.grid(row=0, column=0, padx=(4, 4), sticky='w')

                change_button = CTkButton(
                    row_frame,
                    text=L('mod_manager_change_character_button', 'Change'),
                    width=54,
                    height=22,
                    font=('Microsoft YaHei', 11),
                    fg_color='#34373d',
                    hover_color='#454a54',
                    text_color='#cfd6e0',
                    corner_radius=5,
                )
                change_button.configure(command=lambda e=entry, b=change_button: self._show_character_menu(e, b))
                change_button.grid(row=0, column=1, padx=(4, 6), sticky='e')

                self._row_widgets.append(row_frame)
                row += 1

    def _set_status(self, text: str, color: str = '#9aa4b2'):
        self.status_label.configure(text=text, text_color=color)

    def _handle_search_changed(self, *args):
        if self._ui_built and self.config_manager is not None and not self.is_hidden:
            self._rebuild_rows()

    def _toggle_group(self, group_key: str):
        if hasattr(self, '_search_var') and self._search_var.get().strip():
            return
        if group_key in self._collapsed_groups:
            self._collapsed_groups.discard(group_key)
        else:
            self._collapsed_groups.add(group_key)
        # Defer rebuild to avoid destroying the group header button inside its own callback
        self.after(10, self._rebuild_rows)

    def _mark_dirty(self):
        self._dirty = True
        self._confirm_discard = False
        self._confirm_refresh = False
        self._set_status(L('mod_manager_status_unsaved', 'Unsaved changes'), '#e0a020')

    # endregion

    # region Interactions

    def _handle_toggle(self, entry, var):
        enabled = bool(var.get())
        entry.enabled = enabled
        self._dirty = True
        self._confirm_discard = False
        self._confirm_refresh = False
        if enabled and entry.character_recognized:
            for other in self.config_manager.entries:
                if other is entry:
                    continue
                if other.character_recognized and other.character == entry.character and other.enabled:
                    other.enabled = False
                    other_var = self._check_vars.get(other.key)
                    if other_var is not None:
                        other_var.set(False)
            self._set_status(
                L('mod_manager_mutex_hint', 'Only one mod per character can be enabled; other switches were turned off.')
                + '  ·  ' + L('mod_manager_status_unsaved', 'Unsaved changes'),
                '#e0a020',
            )
        else:
            self._mark_dirty()

    def handle_disable_all(self):
        if self.config_manager is None or not self.config_manager.entries:
            return
        changed = False
        for entry in self.config_manager.entries:
            if entry.enabled:
                entry.enabled = False
                changed = True
        if not changed:
            return
        for var in self._check_vars.values():
            var.set(False)
        self._mark_dirty()

    def _show_character_menu(self, entry, button):
        menu = None
        try:
            menu = tkinter.Menu(self, tearoff=0)
            current = entry.character if entry.character_recognized else ''
            unknown_label = L('mod_manager_unknown_character', 'Unrecognized character')
            menu.add_command(
                label=('✓ ' if not current else '   ') + unknown_label,
                command=lambda e=entry: self._assign_character(e, ''),
            )
            menu.add_separator()
            characters = set(CHARACTER_ALIASES.keys())
            for e in self.config_manager.entries:
                if e.character_recognized and e.character:
                    characters.add(e.character)
            for character in sorted(characters, key=str.casefold):
                menu.add_command(
                    label=('✓ ' if character == current else '   ') + character,
                    command=lambda c=character, e=entry: self._assign_character(e, c),
                )
            x = button.winfo_rootx()
            y = button.winfo_rooty() + button.winfo_height()
            menu.tk_popup(x, y)
        except Exception:
            log.exception('Failed to show character selection menu')
        finally:
            if menu is not None:
                try:
                    menu.grab_release()
                except Exception:
                    pass

    def _assign_character(self, entry, character: str):
        if self.config_manager is None:
            return
        character = (character or '').strip()
        current = entry.character if entry.character_recognized else ''
        if character == current:
            return
        self.config_manager.set_character_override(entry, character)
        disabled_other = False
        if entry.enabled and entry.character_recognized:
            for other in self.config_manager.entries:
                if other is entry:
                    continue
                if other.character_recognized and other.character == entry.character and other.enabled:
                    other.enabled = False
                    disabled_other = True
        self._dirty = True
        self._confirm_discard = False
        self._confirm_refresh = False
        self._update_header()
        self._rebuild_rows()
        if disabled_other:
            self._set_status(
                L('mod_manager_mutex_hint', 'Only one mod per character can be enabled; other switches were turned off.')
                + '  ·  ' + L('mod_manager_status_unsaved', 'Unsaved changes'),
                '#e0a020',
            )
        else:
            self._mark_dirty()

    def handle_save(self):
        if self.config_manager is None:
            return
        try:
            result = self.config_manager.apply()
            self.config_manager.scan()
            self._dirty = False
            self._confirm_discard = False
            self._confirm_refresh = False
            self._update_header()
            self._rebuild_rows()
            status = L(
                'mod_manager_status_saved',
                'Saved. Press F10 in game to reload (move away from the character first).',
            )
            if result.warnings:
                status += '  ' + '; '.join(result.warnings)
            self._set_status(status, '#5fb878')
        except Exception as e:
            log.exception('Failed to save mod configuration')
            self._set_status(
                L('mod_manager_save_failed', 'Failed to save mod configuration:\n\n{error}').format(error=str(e)),
                '#db3434',
            )

    # endregion


class ModManagerCloseButton(UIImageButton):
    def __init__(self, master, command=None):
        super().__init__(
            x=1085,
            y=105,
            width=18,
            height=18,
            button_image_path='button-system-close.png',
            button_normal_opacity=0.8,
            button_hover_opacity=1,
            button_selected_opacity=1,
            bg_image_path='button-system-background.png',
            bg_width=24,
            bg_height=24,
            bg_normal_opacity=0,
            bg_hover_opacity=0.1,
            bg_selected_opacity=0.2,
            command=command or (lambda: Events.Fire(Events.Application.CloseModManager())),
            master=master)
        self.set_tooltip('Close', delay=0.1)
