import webbrowser

import core.event_manager as Events
import core.path_manager as Paths
import core.config_manager as Config
import gui.vars as Vars

from core.locale_manager import L

from core.config.enums import LogLevel

from gui.enums import Stage
from gui.classes.containers import UIFrame
from gui.classes.widgets import UIText, UIImageButton
from gui.windows.main.launcher_frame.top_bar import TopBarFrame
from gui.windows.main.launcher_frame.bottom_bar import BottomBarFrame
from gui.windows.main.launcher_frame.tool_bar import ToolBarFrame
from gui.windows.settings.settings_frame import SettingsFrame
from gui.windows.main.mod_manager_frame.mod_manager_frame import ModManagerFrame


class LauncherFrame(UIFrame):
    def __init__(self, master, minimal=False):
        super().__init__(master, width=master.cfg.width, height=master.cfg.height, fg_color='transparent')

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.canvas.grid(row=0, column=0)

        if minimal:
            self.set_background_image(f'background-image-xxmi.webp', width=master.cfg.width,height=master.cfg.height)
            return

        # Background
        self.update_background(Config.Launcher.active_importer)

        # Top Panel
        self.put(TopBarFrame(self, self.canvas))

        # Bottom Panel
        self.put(BottomBarFrame(self, self.canvas, width=master.cfg.width, height=master.cfg.height)).grid(row=0, column=0, sticky='swe')

        # Game Tiles Panel
        self.put(SelectGameText(self))
        for index, importer_id in enumerate(Config.Importers.__dict__.keys()):
            self.put(GameTileButton(self, index, importer_id))

        # Action Panel
        self.put(UpdateButton(self))
        tools_button = self.put(ToolsButton(self))
        self.put(StartButton(self, tools_button))
        self.put(InstallButton(self, tools_button))
        self.put(LogLevelText(self))
        self.put(ToolBarFrame(self, self.canvas))

        # Package versions
        self.put(LauncherVersionText(self))
        self.put(XXMIVersionText(self))
        self.put(ImporterVersionText(self))
        self.put(AnimationInfoText(self))

        # Settings Frame
        self.put(SettingsFrame(self, self.canvas))

        # Mod Manager Frame
        self.put(ModManagerFrame(self, self.canvas))

        # Donate Frame
        self.subscribe(Events.Application.OpenDonationCenter, self.handle_open_donation_center)

        # from gui.windows.main.message_frame.message_frame import MessageFrame
        # message_frame = self.put(MessageFrame(
        #     self, self.canvas, title='Performance Notification', message=text,
        #     checkbox_options=checkbox_options,
        #     confirm_text='Disable Selected', cancel_text='Ignore'))
        # message_frame.show()

        # Application Events
        self.subscribe(
            Events.Application.Ready,
            lambda event: Events.Fire(Events.GUI.LauncherFrame.StageUpdate(Stage.Ready)))
        self.subscribe(
            Events.PackageManager.StartDownload,
            lambda event: Events.Fire(Events.GUI.LauncherFrame.StageUpdate(Stage.Download)))
        self.subscribe(
            Events.Application.Busy,
            lambda event: Events.Fire(Events.GUI.LauncherFrame.StageUpdate(Stage.Busy)))
        self.subscribe(
            Events.Application.LoadImporter,
            lambda event: self.update_background(event.importer_id))

        self.subscribe(Events.Application.OpenSettings, self.pause_background_animation)
        self.subscribe(Events.Application.CloseSettings, self.resume_background_animation)
        self.subscribe(Events.Application.OpenModManager, self.pause_background_animation)
        self.subscribe(Events.Application.CloseModManager, self.resume_background_animation)
        self.subscribe(Events.GUIEvents.PauseAnimations, self.pause_background_animation)
        self.subscribe(Events.GUIEvents.ResumeAnimations, self.resume_background_animation)

        master.bind("<FocusIn>", self.resume_background_animation)
        master.bind("<FocusOut>", self.pause_background_animation)

    def update_background(self, importer_id):
        background_image_path = f'background-image-{importer_id.lower()}.webp'

        if self.background_image and self.background_image.image_path == background_image_path:
            return

        should_restart_animation = self.background_image is not None

        self.set_background_image(
            background_image_path,
            width=self.master.cfg.width,
            height=self.master.cfg.height,
            anim_start_delay=-1,
        )

        if should_restart_animation:
            self.background_image.start_animation()

    def pause_background_animation(self, event):
        if isinstance(event, Events.GUIEvents.PauseAnimations):
            reason = "event"
        elif isinstance(event, Events.Application.OpenSettings):
            reason = "settings"
        elif isinstance(event, Events.Application.OpenModManager):
            reason = "mod_manager"
        else:
            reason = None
        self.background_image.pause_animation(reason)

    def resume_background_animation(self, event):
        if isinstance(event, Events.GUIEvents.ResumeAnimations):
            reason = "event"
        elif isinstance(event, Events.Application.CloseSettings):
            reason = "settings"
        elif isinstance(event, Events.Application.CloseModManager):
            reason = "mod_manager"
        else:
            reason = None
        self.background_image.resume_animation(reason)

    def handle_open_donation_center(self, event: Events.Application.OpenDonationCenter):
        from gui.windows.main.donate_frame.donate_frame import DonateFrame
        donate_frame = self.put(DonateFrame(self, self.canvas))
        donate_frame.set_content(mode=event.mode, model_importer=event.model_importer, num_sessions=event.launch_count)
        donate_frame.show()


class SelectGameText(UIText):
    def __init__(self, master):
        super().__init__(x=32,
                         y=505,
                         text=L('launcher_select_games_text', 'Select Games To Mod:'),
                         font=('Microsoft YaHei', 24, 'bold'),
                         fill='white',
                         activefill='white',
                         anchor='nw',
                         master=master)
        self.subscribe(Events.Application.LoadImporter, self.handle_load_importer)
        self.subscribe(Events.GUI.LauncherFrame.StageUpdate, self.handle_stage_update)
        # self.subscribe_show(
        #     Events.GUI.LauncherFrame.StageUpdate,
        #     lambda event: event.stage == Stage.Ready)

    def handle_load_importer(self, event):
        self.show(self.stage == Stage.Ready and event.importer_id == 'XXMI')

    def handle_stage_update(self, event):
        self.stage = event.stage
        self.show(self.stage == Stage.Ready and Config.Launcher.active_importer == 'XXMI')


class GameTileButton(UIImageButton):
    def __init__(self, master, pos_id, importer_id):
        super().__init__(
            x=125+pos_id*206,
            y=600,
            button_image_path='game-tile-background.png',
            width=184,
            height=102,
            button_normal_opacity=0.35,
            button_hover_opacity=0.65,
            button_selected_opacity=1,
            button_normal_brightness=1,
            button_selected_brightness=1,
            bg_image_path=f'game-tile-{importer_id.lower()}.png',
            bg_width=180,
            bg_height=100,
            bg_normal_opacity=0.75,
            bg_hover_opacity=0.75,
            bg_selected_opacity=1,
            bg_normal_brightness=0.6,
            bg_selected_brightness=1,
            command=lambda: Events.Fire(Events.Application.ToggleImporter(importer_id=importer_id)),
            master=master)

        self.eye_button_image = self.put(UIImageButton(
            x=self._x + 72, y=self._y - 36,
            button_image_path='eye-show.png',
            width=28,
            height=28,
            button_normal_opacity=0,
            button_hover_opacity=1,
            button_selected_opacity=0,
            bg_image_path=f'eye-hide.png',
            bg_width=28,
            bg_height=28,
            bg_normal_opacity=0,
            bg_hover_opacity=0,
            bg_selected_opacity=1,
            master=master))

        self.eye_button_image.bind("<ButtonPress-1>", self._handle_button_press)
        self.eye_button_image.bind("<ButtonRelease-1>", self._handle_button_release)
        self.eye_button_image.bind("<Enter>", self._handle_enter)
        self.eye_button_image.bind("<Leave>", self._handle_leave)

        self.importer_id = importer_id

        self.subscribe(Events.Application.LoadImporter, self.handle_load_importer)
        self.subscribe(Events.GUI.LauncherFrame.StageUpdate, self.handle_stage_update)
        self.subscribe(Events.GUI.LauncherFrame.ToggleImporter, self.handle_toggle_importer)

        try:
            idx = Config.Launcher.enabled_importers.index(importer_id)
            self.set_selected(True)
        except ValueError:
            self.set_selected(False)

    def handle_load_importer(self, event):
        self.show(self.stage == Stage.Ready and event.importer_id == 'XXMI')

    def handle_stage_update(self, event):
        self.stage = event.stage
        self.show(self.stage == Stage.Ready and Config.Launcher.active_importer == 'XXMI')

    def handle_toggle_importer(self, event):
        if event.importer_id != self.importer_id:
            return
        self.set_selected(event.show)

    def _handle_enter(self, event):
        super()._handle_enter(event)
        Events.Fire(Events.GUI.LauncherFrame.HoverImporter(importer_id=self.importer_id, hover=True))
        self.eye_button_image._handle_enter(event)
        if self.selected:
            self.eye_button_image.set_selected(self.selected)

    def _handle_leave(self, event):
        super()._handle_leave(event)
        Events.Fire(Events.GUI.LauncherFrame.HoverImporter(importer_id=self.importer_id, hover=False))
        self.eye_button_image._handle_leave(event)
        self.eye_button_image.set_selected(False)

    def set_selected(self, selected: bool = False):
        super().set_selected(selected)
        if self.hovered:
            self.eye_button_image.set_selected(selected)


class MainActionButton(UIImageButton):
    def __init__(self, **kwargs):
        self.command = kwargs['command']
        defaults = {}
        defaults.update(
            y=640,
            height=64,
            button_normal_opacity=0.95,
            button_hover_opacity=1,
            button_normal_brightness=0.95,
            button_hover_brightness=1,
            button_selected_brightness=0.8,
            bg_normal_opacity=0.95,
            bg_hover_opacity=1,
            bg_normal_brightness=0.95,
            bg_hover_brightness=1,
            bg_selected_brightness=0.8,
        )
        defaults.update(kwargs)
        super().__init__(**defaults)
        self.stage = None
        self.subscribe(Events.Application.LoadImporter, self.handle_load_importer)
        self.subscribe(Events.GUI.LauncherFrame.StageUpdate, self.handle_stage_update)

    def handle_load_importer(self, event):
        self.show(self.stage == Stage.Ready and event.importer_id != 'XXMI')

    def handle_stage_update(self, event):
        self.stage = event.stage
        self.show(self.stage == Stage.Ready and Config.Launcher.active_importer != 'XXMI')


class UpdateButton(MainActionButton):
    def __init__(self, master):
        super().__init__(
            x=800,
            width=64,
            button_image_path='button-update.png',
            command=lambda: Events.Fire(Events.Application.Update(force=True)),
            master=master)
        self.subscribe(Events.PackageManager.VersionNotification, self.handle_version_notification)

    def handle_version_notification(self, event):
        pending_update_message = []

        for package_name, package in event.package_states.items():
            if package_name == Config.Launcher.active_importer and not package.installed_version:
                pending_update_message = []
                break
            if package.latest_version != '' and (package.installed_version != package.latest_version):
                pending_update_message.append(
                    f'* {package_name}: {package.installed_version or 'N/A'} → {package.latest_version}')

        if len(pending_update_message) > 0:
            self.enabled = True
            self.set_tooltip(L('launcher_update_button_tooltip', """
                ## Update packages to latest versions:
                {pending_update_message}
                
                <font color="#3366ff">*Hover over versions in the bottom-left corner to view update descriptions.*</font>
            """).format(
                pending_update_message='\n'.join(pending_update_message)
            ), delay=0)
            self.show(self.stage == Stage.Ready and Config.Launcher.active_importer != 'XXMI')
        else:
            self.enabled = False
            self.hide()


class StartButton(MainActionButton):
    def __init__(self, master, tools_button):
        super().__init__(
            x=1023,
            width=32,
            height=32,
            button_image_path='button-start.png',
            button_x_offset=17,
            bg_image_path='button-start-background.png',
            bg_width=340,
            bg_height=64,
            text=L('launcher_start_button', 'Start'),
            text_x_offset=17,
            text_y_offset=-1,
            font=('Microsoft YaHei', 23, 'bold'),
            command=lambda: Events.Fire(Events.Application.Launch()),
            auto_offset='center',
            auto_offset_pad=7,
            master=master)
        self.tools_button = tools_button
        self.stage = None
        self.subscribe(
            Events.PackageManager.VersionNotification,
            self.handle_version_notification)

    def handle_version_notification(self, event):
        package_state = event.package_states.get(Config.Launcher.active_importer, None)
        if package_state is None:
            return
        installed = package_state.installed_version != ''
        self.set_enabled(installed)
        self.show(self.stage == Stage.Ready and Config.Launcher.active_importer != 'XXMI')

    def _handle_enter(self, event):
        self.tools_button._handle_enter(None, True)
        super()._handle_enter(self)

    def _handle_leave(self, event):
        self.tools_button._handle_leave(None, True)
        super()._handle_leave(self)

    def _handle_button_press(self, event):
        self.tools_button.set_selected(True)
        super()._handle_button_press(self)

    def _handle_button_release(self, event):
        self.tools_button.selected = False
        self.tools_button._handle_leave(None, True)
        super()._handle_button_release(self)


class InstallButton(MainActionButton):
    def __init__(self, master, tools_button):
        super().__init__(
            x=1023,
            width=32,
            height=32,
            # button_image_path='button-start.png',
            # button_x_offset=-14,
            bg_image_path='button-start-background.png',
            bg_width=340,
            bg_height=64,
            text=L('launcher_install_button', 'Install'),
            text_x_offset=18,
            text_y_offset=-1,
            font=('Microsoft YaHei', 23, 'bold'),
            command=lambda: Events.Fire(Events.ModelImporter.Install()),
            master=master)
        self.tools_button = tools_button
        self.subscribe(
            Events.PackageManager.VersionNotification,
            self.handle_version_notification)

    def handle_version_notification(self, event):
        package_state = event.package_states.get(Config.Launcher.active_importer, None)
        if package_state is None:
            return
        not_installed = package_state.installed_version == ''
        self.set_enabled(not_installed)
        self.show(self.stage == Stage.Ready and Config.Launcher.active_importer != 'XXMI')

    def _handle_enter(self, event):
        self.tools_button._handle_enter(None, True)
        super()._handle_enter(self)

    def _handle_leave(self, event):
        self.tools_button._handle_leave(None, True)
        super()._handle_leave(self)

    def _handle_button_press(self, event):
        self.tools_button.set_selected(True)
        super()._handle_button_press(self)

    def _handle_button_release(self, event):
        self.tools_button.selected = False
        self.tools_button._handle_leave(None, True)
        super()._handle_button_release(self)


class ToolsButton(MainActionButton):
    def __init__(self, master):
        super().__init__(
            x=1210,
            width=37,
            button_image_path='button-tools.png',
            command=lambda: True,
            master=master)

    def _handle_enter(self, event, suppress=False):
        if not suppress:
            Events.Fire(Events.GUI.LauncherFrame.ToggleToolbox(show=True))
        super()._handle_enter(self)

    def _handle_leave(self, event, suppress=False):
        if not suppress:
            Events.Fire(Events.GUI.LauncherFrame.ToggleToolbox(hide_on_leave=True))
        super()._handle_leave(self)


class PackageVersionText(UIImageButton):
    def __init__(self, **kwargs):
        defaults = {}
        defaults.update(
            width=32,
            height=32,
            text='',
            font=('Consolas', 16),
            fill='#999999',
            activefill='white',
            anchor='nw',
            command=self.open_dev_blog_link,
        )
        defaults.update(kwargs)
        super().__init__(**defaults)
        self.stage = None
        self.package_name = ''
        self.set_tooltip(self.get_tooltip, delay = 0)
        self.subscribe(Events.GUI.LauncherFrame.StageUpdate, self.handle_stage_update)
        self.package_aliases = {
            'Launcher': 'XXMI Launcher',
            'XXMI': 'XXMI DLL',
        }
        self.dev_blog_links = {
            'XXMI-Launcher': 'https://www.patreon.com/collection/1552149',
            'XXMI-Libs-Package': 'https://www.patreon.com/collection/1552154',
            'WWMI-Package': 'https://www.patreon.com/collection/1552139',
        }
        self.bind("<ButtonRelease-3>", self.open_changelog_link)

    def handle_stage_update(self, event):
        self.stage = event.stage
        self.show(self.stage == Stage.Ready and Config.Launcher.active_importer != 'XXMI')

    def open_dev_blog_link(self):
        package = Events.Call(Events.PackageManager.GetPackage(self.package_name))
        metadata = package.metadata
        dev_blog_link = self.dev_blog_links.get(metadata.github_repo_name, None)
        if dev_blog_link is not None:
            webbrowser.open(dev_blog_link)
        else:
            webbrowser.open(f'https://github.com/{metadata.github_repo_owner}/{metadata.github_repo_name}/releases')

    def open_changelog_link(self, event):
        package = Events.Call(Events.PackageManager.GetPackage(self.package_name))
        metadata = package.metadata
        webbrowser.open(f'https://github.com/{metadata.github_repo_owner}/{metadata.github_repo_name}/releases')

    def get_tooltip(self):
        package = Events.Call(Events.PackageManager.GetPackage(self.package_name))

        installed_release_notes = None

        if not package.deployed_version:
            if package.installed_version:
                package_release_notes = L('package_state_not_deployed', """
                    # {package_name} is not deployed.
                    Press **{launcher_start_button}** to deploy the installed package automatically.
                """)
            else:
                package_release_notes = L('package_state_not_installed', """
                    # {package_name} is not installed.
                    Press **{launcher_install_button}** to install the package.
                """)
        elif package.deployed_version == "X.X.X":
            package_release_notes = L('package_state_unknown_source', """
                # {package_name} is not recognized.
                If you installed it manually, continue with care.
                Otherwise, consider running **Repair {active_importer}**.
            """)
        else:
            if package.installed_version == package.cfg.latest_version and package.cfg.deployed_release_notes:
                package_release_notes = L('package_release_notes_up_to_date', """
                    # What's new in {package_name} v{new_package_version}:
                    {installed_release_notes}
                """)
                installed_release_notes = package.cfg.deployed_release_notes
            elif package.installed_version != package.cfg.latest_version and package.cfg.latest_release_notes:
                package_release_notes = L('package_release_notes_update_available', """
                    # Update {package_name} to v{new_package_version} for:
                    {latest_release_notes}
                """)
            else:
                package_release_notes = L('package_release_notes_unavailable', """
                    # Package release notes are unavailable.
                """)

        if self.package_name == 'Launcher':
            package_description = L('package_description_launcher', """
                *This package is XXMI Launcher App itself and defines its features.*
            """)
        elif self.package_name == 'XXMI':
            package_description = L('package_description_xxmi_libraries', """
                *XXMI Libraries package is custom 3dmigoto build fiddling with data between GPU and a game process.*
            """)
        else:
            package_description = L('package_description_model_importer', """
                *Model Importer package offers a set of API functions required for mods to work in given game.*
            """)
        if self.package_name in ['Launcher', 'XXMI', 'WWMI']:
            actions_tooltip = L('package_description_tooltip_open_github_changelog', """
                <font color="#3366ff">*<u>Left-Click</u> to open {package_name} Dev Blog on Patreon.*</font>
                <font color="#3366ff">*<u>Right-Click</u> to open {package_name} GitHub releases for full changelog.*</font>
            """)
        else:
            actions_tooltip = L('package_description_tooltip_open_dev_blog', """
                <font color="#3366ff">*<u>Left-Click</u> to open {package_name} GitHub releases for full changelog.*</font>
            """)

        txt = L('package_release_notes', """
            {package_release_notes}
            
            {actions_tooltip}
            <font color="#aaaaaa">{package_description}</font>
        """).format(
            package_release_notes=package_release_notes,
            actions_tooltip=actions_tooltip
        )

        return txt.format(
            package_name=self.package_aliases.get(package.metadata.package_name, package.metadata.package_name),
            package_description=package_description,
            active_importer=Config.Launcher.active_importer,
            installed_package_version=package.installed_version,
            new_package_version=package.cfg.latest_version,
            latest_release_notes=package.cfg.latest_release_notes,
            installed_release_notes=installed_release_notes
        )


class LauncherVersionText(PackageVersionText):
    def __init__(self, master):
        super().__init__(x=20,
                         y=680,
                         master=master)
        self.package_name = 'Launcher'
        self.subscribe(Events.PackageManager.VersionNotification, self.handle_version_notification)

    def handle_stage_update(self, event):
        self.stage = event.stage
        self.show(self.stage == Stage.Ready)

    def handle_version_notification(self, event):
        self.set_text(f'LAUNCHER {event.package_states["Launcher"].installed_version}')


class XXMIVersionText(PackageVersionText):
    def __init__(self, master):
        super().__init__(x=160,
                         y=680,
                         master=master)
        self.subscribe(Events.Application.LoadImporter, self.handle_load_importer)
        self.subscribe(Events.PackageManager.VersionNotification, self.handle_version_notification)
        self.package_name = 'XXMI'

    def handle_load_importer(self, event):
        self.show(self.stage == Stage.Ready and event.importer_id != 'XXMI')

    def handle_version_notification(self, event):
        package_state = event.package_states.get('XXMI', None)
        if package_state is None:
            return
        if package_state.deployed_version:
            self.set_text(f'XXMI {package_state.deployed_version}')
        else:
            self.set_text(f'XXMI N/A')


class ImporterVersionText(PackageVersionText):
    def __init__(self, master):
        super().__init__(x=265,
                         y=680,
                         master=master)
        self.subscribe(Events.Application.LoadImporter, self.handle_load_importer)
        self.subscribe(Events.PackageManager.VersionNotification, self.handle_version_notification)

    def handle_load_importer(self, event):
        self.show(self.stage == Stage.Ready and event.importer_id != 'XXMI')

    def handle_version_notification(self, event):
        package_state = event.package_states.get(Config.Launcher.active_importer, None)
        if package_state is None:
            return
        package_name = Config.Launcher.active_importer
        if package_state.installed_version:
            self.set_text(f'{package_name} {package_state.installed_version}')
        else:
            self.set_text(f'{package_name} N/A')

    def get_tooltip(self, package_name=''):
        self.package_name = Config.Launcher.active_importer
        return super().get_tooltip()


class LogLevelText(UIText):
    def __init__(self, master):
        super().__init__(
            x=1040,
            y=675,
            text="",
            font=('Asap', 20),
            fill='#ff2929',
            activefill='#ff4040',
            anchor='n',
            master=master
        )

        self.subscribe_show(Events.GUI.LauncherFrame.StageUpdate, lambda event: event.stage == Stage.Ready)

        self.subscribe(Events.Application.ConfigUpdate, self.handle_config_update)

        self.set_tooltip(lambda: L("importer_settings_log_level_option_menu_tooltip", """
            Controls how verbose **d3d11_log.txt** file is.
            
            * **{importer_settings_log_level_disabled}**: Log nothing.
            * **{importer_settings_log_level_warning}**: Log warnings and overlay messages.
            * **{importer_settings_log_level_info}**: Also log API usage calls.
            * **{importer_settings_log_level_debug}**: Also log super verbose massive debug output.
        """)
         + "\n\n"
         + (
             '<font color="#666666">'
             f"{L('settings_title', 'Settings')} › "
             f"{Config.Launcher.active_importer} › "
             f"{L('launcher_settings_logging_section_label', 'Logging')} › "
             f"{L('launcher_settings_log_verbosity_label', 'Log File Output Verbosity')}"
             "</font>"
         ))

    def handle_config_update(self, event=None):
        try:
            self.enabled = Config.Launcher.active_importer != 'XXMI' and Config.Active.Migoto.log_level != LogLevel.DISABLED
            self.set(f"{L("launcher_settings_logging_section_label", "Logging")}: {Config.Active.Migoto.log_level.value.relocalize()}")
            self.show()
        except Exception:
            pass


class AnimationInfoText(UIText):
    UPDATE_INTERVAL_MS = 250

    def __init__(self, master):
        super().__init__(
            master=master,
            x=640,
            y=680,
            text='',
            justify='center',
            font=('Consolas', 16),
            fill='#ffffff',
            activefill='#f0f0f0',
            anchor='n',
        )
        self._update_id = None

        self.subscribe(Events.Application.ConfigUpdate, self.handle_config_update)

        self.set_tooltip(lambda: L("launcher_frame_animation_info_tooltip", """
            Displays animated background FPS information.

            * `Render`: FPS of GUI drawing engine.
                - Affected by the launcher window size.
            * `Decoder`: FPS of video decoding stream.
                - Affected by the source video resolution and format.
                - Capped at `60`, since GUI render can't go faster on modern CPUs.
            * `Source`: FPS of the video file itself.
        """)
         + "\n\n"
         + (
             '<font color="#666666">'
             f"{L('settings_title', 'Settings')} › "
             f"{L('settings_tab_launcher', 'Launcher')} › "
             f"{L('settings_tab_launcher', 'Launcher')} › "
             f"{L("launcher_settings_dev_mode_checkbox", "Theme Developer Mode")}"
             "</font>"
         ))

    def _update_text(self):
        self._update_id = None

        info = self.master.background_image.get_animation_info()

        if info is None:
            self.set('')
        else:
            self.set(f"Render: {info.render_fps:2.1f}  Decoder: {info.filter_fps:2.1f}  Source: {info.source_fps:2.1f}")

        self._update_id = self.after(self.UPDATE_INTERVAL_MS, self._update_text)

    def handle_config_update(self, event=None):
        if Config.Launcher.theme_dev_mode:
            if self._update_id is None:
                self._update_text()
                self._show()
        else:
            if self._update_id is not None:
                self.after_cancel(self._update_id)
                self._update_id = None
                self._hide()