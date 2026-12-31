import logging
import os
import sys
import shutil
import winreg
import ctypes
import winshell
import pythoncom
import re

from datetime import datetime
from pathlib import Path
from typing import Any
from dataclasses import dataclass, field
from enum import Enum

import core.path_manager as Paths
import core.event_manager as Events
import core.config_manager as Config

from core.locale_manager import L
from core.platforms.game import Game
from core.config.enums import GameLaunch, StartMethod, ProcessStartMethodLegacy, ProcessPriority, WindowMode, InjectMode, InjectModeLegacy, LogLevel
from core.package_manager import Package, PackageMetadata
from core.utils.process_manager import LaunchContext

from core.mod_manager import ModManager
from core.mod_config import ModConfigManager, SUPPORTED_IMPORTERS
from core.utils.ini_handler import IniHandler, IniHandlerSettings

log = logging.getLogger(__name__)


class SettingType(Enum):
    Constant = 'constant'
    Bool = 'bool'
    Map = 'map'


@dataclass
class ModelImporterConfig:
    game_exe_names: list[str] = field(default_factory=lambda: [])
    process_exe_names: list[str] = field(default_factory=lambda: [])
    process_exe_rel_paths: list[str] = field(default_factory=lambda: [])
    game_folder_names: list[str] = field(default_factory=lambda: [])
    game_folder_children: list[str] = field(default_factory=lambda: [])
    launcher_folder_names: list[str] = field(default_factory=lambda: [])
    launcher_folder_files: list[str] = field(default_factory=lambda: [])
    package_name: str = ''
    importer_folder: str = ''
    game_folder: str = ''
    launcher_folder: str = ''
    use_launch_options: bool = True
    overwrite_ini: bool = True
    process_priority: ProcessPriority = ProcessPriority.NORMAL
    process_timeout: int = 30
    xxmi_dll_inject_mode: InjectMode = InjectMode.HOOK
    xxmi_dll_init_delay: int = 0
    window_mode: WindowMode = WindowMode.BORDERLESS
    run_pre_launch_enabled: bool = False
    run_pre_launch: str = ''
    run_pre_launch_signature: str = ''
    run_pre_launch_wait: bool = True
    custom_launch: str = ''
    custom_launch_signature: str = ''
    run_post_load_enabled: bool = False
    run_post_load: str = ''
    run_post_load_signature: str = ''
    run_post_load_wait: bool = True
    extra_libraries_enabled: bool = False
    extra_libraries: str = ''
    extra_libraries_signature: str = ''
    deployed_migoto_signatures: dict[str, str] = field(default_factory=lambda: {})
    shortcut_deployed: bool = False
    d3dx_ini: dict[str, dict[str, dict[str, Any]]] = field(default_factory=lambda: {})
    configure_game: bool = True
    launch_count: int = -1

    # New
    game: Game = Game.ARKNIGHTS_ENDFIELD
    game_launch: GameLaunch = GameLaunch.DIRECT
    game_process_exe_enabled: bool = False
    game_process_exe: str = ""
    start_method: StartMethod = StartMethod.NATIVE
    configure_platform_launch_options: bool = True
    skip_platform_game_launcher: bool = True
    d3d11_mode_cmd_args: str = ""
    d3d11_mode_cmd_args_warned: bool = False

    # Removed
    custom_launch_inject_mode: InjectModeLegacy = InjectModeLegacy.OPTION_REMOVED
    custom_launch_enabled: bool = False
    process_start_method: ProcessStartMethodLegacy = ProcessStartMethodLegacy.OPTION_REMOVED

    @property
    def importer_path(self) -> Path:
        importer_path = Path(self.importer_folder)
        if importer_path.is_absolute():
            return importer_path
        else:
            return Paths.App.Root / importer_path

    @property
    def extra_dll_paths(self) -> list[Path]:
        dll_paths = []
        for dll_path in self.extra_libraries.split('\n'):
            if len(dll_path) == 0:
                continue
            dll_path = Path(dll_path.strip())
            if not dll_path.is_absolute():
                dll_path = Paths.App.Root / dll_path
            if dll_path.is_file():
                dll_paths.append(dll_path)
            else:
                raise ValueError(L('error_extra_library_not_found', """
                    Failed to inject extra library {dll_path}:
                    File not found!
                    Please check Advanced Settings → Inject Libraries.
                """).format(dll_path=dll_path))
        return dll_paths

    def is_xxmi_dll_used(self) -> bool:
        # Always True for HOOK / DIRECT.
        if self.xxmi_dll_inject_mode != InjectMode.SKIP:
            return True
        # SKIP - XXMI DLL may be listed in Extra Libraries
        return self.is_xxmi_dll_in_extra_libraries()

    def is_xxmi_dll_in_extra_libraries(self) -> bool:
        # Extra Libraries disabled - it doesn't matter if XXMI DLL is listed there
        if not self.extra_libraries_enabled:
            return False
        # Detect XXMI DLL in Extra Libraries
        if self.importer_path / 'd3d11.dll' in self.extra_dll_paths:
            return True
        return False


class ModelImporterCommandFileSection(Enum):
    PreInstall = 'PreInstall'
    PostInstall = 'PostInstall'
    PreLaunch = 'PreLaunch'


class ModelImporterCommandFileHandler:
    def __init__(self, ini_path):
        self.ini_path = ini_path
        self.ini = None
        self.load_ini()

    def load_ini(self):
        if not self.ini_path.is_file():
            return

        with open(self.ini_path, 'r', encoding='utf-8') as f:
            self.ini = IniHandler(IniHandlerSettings(option_value_spacing=True, ignore_comments=False), f)

    def execute_command_section(self, cmd_section: ModelImporterCommandFileSection):
        if self.ini is None:
            return

        section = self.ini.get_section(cmd_section.value)

        if section is None:
            return

        supported_commands = {
            'delete': self.cmd_delete
        }

        for (name, value, flag_modified, comments, inline_comment) in section.options:
            command_handler = supported_commands.get(name, None)
            if command_handler is None:
                raise ValueError(L('error_model_importer_unknown_command', 'Unknown command {name}!'))
            try:
                command_handler(value)
            except Exception as e:
                raise ValueError(L('error_model_importer_command_execution_failed', """
                    Failed to execute `{name} = {value}` of auto_update.xcmd!
                    {error_text}
                """).format(name=name, value=value, error_text=e)) from e

    @staticmethod
    def cmd_delete(path: str):
        # Remove any `.` or `..` parts from path for security reasons
        parts = Path(path).parts
        non_dots_parts = []
        for part in parts:
            if part != '..' and part != '.':
                non_dots_parts.append(part)
        path = Path(*non_dots_parts)

        # Limit removal scope to Core and ShaderFixes folders
        valid_roots = ['Core', 'ShaderFixes']
        path_root = non_dots_parts[0]
        if path_root.lower() not in [x.lower() for x in valid_roots]:
            raise ValueError(L('error_model_importer_removal_scope_restricted',
                               'File or folder removal is allowed only from Core or ShaderFixes folder!'))

        # Forbid removal of entire Core or ShaderFixes folder for security reasons
        if len(non_dots_parts) == 1:
            raise ValueError(L('error_model_importer_removal_forbidden',
                               'Explicit removal of entire Core or ShaderFixes folder is not allowed!'))

        # Execute removal for given path
        path = Config.Active.Importer.importer_path.joinpath(path)
        if path.is_file():
            log.debug(f'Removing file {path}...')
            Paths.assert_file_write(path)
            path.unlink()
        elif path.is_dir():
            log.debug(f'Removing folder {path}...')
            Paths.assert_path(path)
            shutil.rmtree(path)


class ModelImporterPackage(Package):
    def __init__(self, metadata: PackageMetadata):
        super().__init__(metadata)
        self.backups_path = None
        self.ini = None
        self.autodetect_patterns: dict[str, re.Pattern] = {}
        self.autodetect_files: dict[str, list[str]] = {}
        self.autodetect_known_paths: list[str] = []

    def validate_game_path(self, game_folder) -> Path:
        game_path = Path(game_folder)
        if not str(game_folder) or str(game_folder) == '.':
            raise ValueError(L('error_model_importer_game_folder_not_specified',
                               'Game installation folder is not specified!'))
        if not game_path.is_absolute() or not game_path.is_dir():
            raise ValueError(L('error_model_importer_game_folder_not_found', 
                               'Specified game installation folder is not found!'))
        return game_path

    def validate_game_exe_path(self, game_path: Path) -> Path:
        for game_exe_name in (Config.Active.Importer.process_exe_names or Config.Active.Importer.game_exe_names):
            # Search game exe directly in game path.
            game_exe_path = game_path / game_exe_name
            if game_exe_path.is_file():
                return game_exe_path

            # Search game exe in known subfolder(s).
            for process_exe_rel_path in Config.Active.Importer.process_exe_rel_paths:
                game_exe_path = game_path / process_exe_rel_path / game_exe_name
                if game_exe_path.is_file():
                    return game_exe_path

            # Search game exe in any subfolder. It must be unique to prevent ambiguity.
            game_exe_paths = list(game_path.rglob(game_exe_name))
            if len(game_exe_paths) == 1:
                game_exe_path = game_exe_paths[0]
                if game_exe_path.is_file():
                    return game_exe_path
            if len(game_exe_paths) > 1:
                raise ValueError(L('error_game_exe_duplicates_found', 'Found {copies_count} copies of game executable {exe_name}').format(
                    copies_count=len(game_exe_paths),
                    exe_name=game_exe_name,
                ))

        raise ValueError(L('error_game_exe_not_found', 'Game executable {exe_name} not found!').format(exe_name=' / '.join(Config.Active.Importer.game_exe_names)))

    def load(self):
        self.subscribe(Events.ModelImporter.ValidateGameFolder, lambda event: self.validate_game_folder(event))
        self.subscribe(Events.ModelImporter.CreateShortcut, lambda event: self.create_shortcut())
        self.subscribe(Events.ModelImporter.OptimizeMods, lambda event: self.optimize_mods(event))
        self.subscribe(Events.ModelImporter.DetectGameFolder, lambda event: self.detect_game_paths(supress_errors=True))
        self.subscribe(Events.ModelImporter.DetectLauncherFolder, lambda event: self.detect_game_launcher_folder())
        self.subscribe(Events.ModelImporter.ValidateLauncherFolder, lambda event: self.validate_game_launcher_folder(event.launcher_folder))
        super().load()
        if self.get_installed_version() != '' and not Config.Active.Importer.shortcut_deployed:
            self.create_shortcut()

    def unload(self):
        self.unsubscribe()
        super().unload()

    def validate_game_folder(self, event):
        game_path = self.validate_game_path(event.game_folder)
        self.validate_game_exe_path(game_path)
        return game_path

    def validate_game_folders(self, game_folders: list[Path]):
        cache, known_paths = [], []
        for game_folder in set(game_folders):
            try:
                game_path = self.validate_game_path(game_folder)
                exe_path = self.validate_game_exe_path(game_path)
                mod_time = exe_path.stat().st_mtime
                if game_path in known_paths:
                    continue
                known_paths.append(game_path)
                cache.append((game_folder, mod_time, game_path, exe_path))
            except:
                continue
        cache.sort(key=lambda data: data[1], reverse=True)
        return cache

    def notify_game_folder_detection_failure(self):
        user_requested_settings = Events.Call(Events.Application.ShowError(
            title=L('message_title_game_detection_failed', "Game Installation Not Found"),
            message=L('message_text_game_detection_failed', """
                Could not find the game installation on your device.
    
                Please set the **{general_settings_game_folder_label}** manually in **General Settings**.
            """),
            confirm_text=L('message_button_open_settings', 'Open Settings'),
            cancel_text=L('message_button_cancel', 'Cancel'),
            modal=True,
        ))

        if user_requested_settings:
            Events.Fire(Events.Application.OpenSettings())

    def notify_game_folder_detection(self, game_folders_index):
        if len(game_folders_index) == 1:
            game_folder_id = 0
            user_confirmed_game_folder = Events.Call(Events.Application.ShowInfo(
                title=L('message_title_game_detected_single', "Game Installation Found"),
                message=L('message_text_game_detected_single', """
                    Please confirm that this is the correct **{general_settings_game_folder_label}**:
                    ```
                    {game_folder}
                    ```
                    Alternatively, set it manually in **General Settings**.
                """).format(game_folder=game_folders_index[0]),
                confirm_text=L('message_button_confirm', 'Confirm'),
                cancel_text=L('message_button_open_settings', 'Open Settings'),
                modal=True,
            ))
            if user_confirmed_game_folder is None:
                user_confirmed_game_folder = True
        else:
            game_folders_index = [
                L("detected_installation", "Detected installation") + f" {i + 1}" + f"<pre><code>{game_folder}</code></pre>"
                for i, game_folder in enumerate(game_folders_index)
            ]
            (user_confirmed_game_folder, game_folder_id) = Events.Call(Events.Application.ShowWarning(
                title=L('message_title_game_detected_multiple', "Multiple Game Installations Found"),
                message=L('message_text_game_detected_multiple', """
                    Please select the correct **{general_settings_game_folder_label}** below, or set it in **General Settings**.
                    
                """),
                confirm_text=L('message_button_confirm', 'Confirm'),
                cancel_text=L('message_button_open_settings', 'Open Settings'),
                radio_options=game_folders_index,
                modal=True,
            ))
        return user_confirmed_game_folder, game_folder_id

    def notify_game_folder_not_configured(self):
        user_requested_settings = Events.Call(Events.Application.ShowError(
            title=L('message_title_game_folder_not_configured', "Game Installation Folder Not Configured"),
            message=L('message_text_game_folder_not_configured', """
                Please set **{general_settings_game_folder_label}** option of **General Settings**.
            """),
            confirm_text=L('message_button_open_settings', 'Open Settings'),
            cancel_text=L('message_button_cancel', 'Cancel'),
            modal=True,
        ))

        if user_requested_settings:
            Events.Fire(Events.Application.OpenSettings())

    def detect_game_paths(self, supress_errors=False):

        try:

            Events.Fire(Events.Application.StatusUpdate(status=L('status_autodetecting_game', 'Autodetecting game installation folder...')))

            # Try to automatically detect the game folder using search algo dedicated for given game
            # Those results are inaccurate as algos try to parse as much path-like strings as possible
            game_folders_candidates = self.autodetect_game_folders()

            # Exclude folders not matching the expected file structure
            # Results are sorted based on game exe last modification time (with latest being at 0 index)
            game_folders = self.validate_game_folders(game_folders_candidates)

            # Notify user if there are no game folders detected
            if len(game_folders) == 0:
                self.notify_game_folder_detection_failure()
                # User is already notified, lets skip error popup
                raise UserWarning

            for data in game_folders:
                log.debug(f'Selected game folder: {data[0]} (modified: {datetime.fromtimestamp(data[1])})')

            # Notify user if about game folder detection, ask which to use if there are more than 1 folder found
            game_folders_index = [x[0] for x in game_folders]
            (user_confirmed_game_folder, game_folder_id) = self.notify_game_folder_detection(game_folders_index)
            if user_confirmed_game_folder is None:
                # User neither confirmed detection result nor decided to open settings
                # With multiple game installations detected it might end up miserably, lets show them error
                raise Exception

            # Set folder with selected game_folder_id as game folder
            game_folder, mod_time, game_path, game_exe_path = game_folders[game_folder_id]

            log.debug(f'Selected game folder: {game_folder} (modified: {datetime.fromtimestamp(mod_time)})')

            # User decided to open Settings
            if not user_confirmed_game_folder:
                Events.Fire(Events.Application.OpenSettings())
                # User is already notified, lets skip error popup
                raise UserWarning

        except UserWarning:
            # Upcast UserWarning
            raise UserWarning

        except Exception as e:
            if supress_errors:
                return
            self.notify_game_folder_not_configured()
            # User is already notified, lets skip error popup
            raise UserWarning

        return game_folder, game_path, game_exe_path

    def install_latest_version(self, clean):
        Events.Fire(Events.PackageManager.InitializeInstallation())

        self.initialize_backup()
        d3dx_ini_path = Config.Active.Importer.importer_path / 'd3dx.ini'
        self.backup(d3dx_ini_path)

        xxmi_cmd_handler = ModelImporterCommandFileHandler(self.downloaded_asset_path / 'Core' / 'auto_update.xcmd')
        xxmi_cmd_handler.execute_command_section(ModelImporterCommandFileSection.PreInstall)

        self.move_contents(self.downloaded_asset_path, Config.Active.Importer.importer_path)
        try:
            self.verify_files_integrity(Config.Active.Importer.importer_path)
        except Exception as e:
            if not Config.Active.Importer.overwrite_ini:
                self.restore(d3dx_ini_path)
            raise e

        xxmi_cmd_handler = ModelImporterCommandFileHandler(Config.Active.Importer.importer_path / 'Core' / 'auto_update.xcmd')
        xxmi_cmd_handler.execute_command_section(ModelImporterCommandFileSection.PostInstall)

        if not Config.Active.Importer.overwrite_ini:
            self.restore(d3dx_ini_path)

        if not Config.Active.Importer.shortcut_deployed:
            self.create_shortcut()

        Paths.verify_path(Config.Active.Importer.importer_path / 'Mods')

    def validate_game_launcher_folder(self, launcher_folder_path: Path):
        pass

    def detect_game_launcher_folder(self):
        pass

    def configure_game_settings(self, game_path: Path | None, game_exe_path: Path | None):
        pass

    def update_d3dx_ini(self, game_exe_name: str, xxmi_dll_version: str | None):
        Events.Fire(Events.Application.StatusUpdate(status=L('status_updating_ini', 'Updating d3dx.ini...')))

        ini_path = Config.Active.Importer.importer_path / 'd3dx.ini'

        Events.Fire(Events.PathManager.VerifyFileAccess(path=ini_path, write=True))

        log.debug(f'Reading d3dx.ini...')

        ini = IniHandler(IniHandlerSettings(ignore_comments=False), Paths.App.read_text(ini_path))

        # Set default game exe as target, can be overridden via XXMI Launcher Config.json:
        # 1. Locate "Importers" > "GIMI" > "Importer" > "d3dx_ini"> "core" > "Loader"
        # 2. Add `"target": "GenshinImpact.exe",` line before `"loader": "XXMI Launcher.exe"`
        ini.set_option('Loader', 'target', game_exe_name)

        self.set_default_ini_values(ini, 'core', SettingType.Constant)
        if Config.Active.Migoto.enforce_rendering:
            self.set_default_ini_values(ini, 'enforce_rendering', SettingType.Constant)

        self.set_default_ini_values(ini, 'enable_hunting', SettingType.Bool, Config.Active.Migoto.enable_hunting)
        self.set_default_ini_values(ini, 'dump_shaders', SettingType.Bool, Config.Active.Migoto.dump_shaders)

        ini.set_option('System', 'dll_initialization_delay', Config.Active.Importer.xxmi_dll_init_delay)

        screen_width, screen_height = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
        ini.set_option('System', 'screen_width', screen_width)
        ini.set_option('System', 'screen_height', screen_height)

        ini.set_option('Logging', 'show_warnings', 0 if Config.Active.Migoto.mute_warnings else 1)

        if xxmi_dll_version is None:
            ini.set_option('Logging', 'calls', (
                1 if Config.Active.Migoto.log_level in [LogLevel.INFO, LogLevel.DEBUG] else 0
            ))
            ini.set_option('Logging', 'debug', (
                1 if Config.Active.Migoto.log_level == LogLevel.DEBUG else 0
            ))

        elif xxmi_dll_version >= "1.2.0":

            ini.set_option('System', 'clear_unknown_settings', 1 if Config.Active.Migoto.clear_unknown_settings else 0)

            ini.set_option('Input', 'input', 1 if Config.Active.Migoto.input else 0)
            option_values = ini.get_option_values('toggle_input', section_name='Input')
            if len(option_values) == 0:
                ini.set_option('Input', 'toggle_input', Config.Active.Migoto.toggle_input)

            ini.set_option('Input', 'input_disable_mode', Config.Active.Migoto.input_disable_mode.name.lower())

            ini.set_option('Logging', 'log_level', Config.Active.Migoto.log_level.name.lower())

        # XXMI DLL validates that process name matches [Loader] loader;
        # this must run after set_default_ini_values('core') so the default XXMI Launcher.exe does not overwrite it.
        # For source runs (python.exe), sync to the current interpreter name; keep XXMI Launcher.exe for packaged builds.
        exe_name = Path(sys.executable).name
        if exe_name.lower().startswith('python'):
            ini.set_option('Loader', 'loader', exe_name)

        if ini.is_modified():
            log.debug(f'Writing d3dx.ini...')
            Paths.App.write_file(ini_path, ini.to_string())

        self.ini = ini

    def set_default_ini_values(self, ini: IniHandler, setting_name: str, setting_type: SettingType, setting_value=None):
        settings = Config.Active.Importer.d3dx_ini.get(setting_name, None)
        if settings is None:
            settings = Config.Active.Importer.__class__().d3dx_ini.get(setting_name, None)
        for section, options in settings.items():
            for option, values in options.items():

                key, value = None, None

                if setting_type == SettingType.Constant:
                    value = values
                elif setting_type == SettingType.Bool:
                    key = 'on' if setting_value else 'off'
                    value = values[key]
                elif setting_type == SettingType.Map:
                    key = setting_value
                    value = values[key]

                if value is None:
                    raise ValueError(L('error_ini_missing_value',
                        'Config is missing value for section `{section}` option `{option}` key `{key}`'
                    ).format(section=section, option=option, key=key))

                try:
                    ini.set_option(section, option, value)
                except Exception as e:
                    raise ValueError(L('error_set_ini_option_failed',
                        'Failed to set section {section} option {option} to {value}: {error_text}'
                   ).format(section=section, option=option, key=key, error_text=e)) from e

    def override_launch_context(
        self,
        launch_context: LaunchContext,
        game_path: Path | None,
        game_exe_path: Path | None,
    ) -> None:
        pass

    def sync_mod_config(self):
        importer_id = Config.Launcher.active_importer
        if importer_id not in SUPPORTED_IMPORTERS:
            return None
        importer_path = Config.Active.Importer.importer_path
        manager = ModConfigManager(
            importer_id=importer_id,
            mods_path=importer_path / 'Mods',
            d3dx_ini_path=importer_path / 'd3dx.ini',
        )
        result = manager.sync()
        # Reset cached ini so following optimize_mods reloads the updated d3dx.ini
        self.ini = None
        if result.warnings:
            log.warning(f'Mod config sync warnings: {"; ".join(result.warnings)}')
        return result

    def optimize_mods(self, event: Events.ModelImporter.OptimizeMods):
        Events.Fire(Events.Application.StatusUpdate(status=L('optimizing_ini_files_in_folder', 'Optimizing INI files in {folder_name} folder...').format(folder_name='Mods')))

        if not event.silent:
            Events.Fire(Events.Application.Busy())

        ini_path = Config.Active.Importer.importer_path / 'd3dx.ini'
        ini = self.ini or IniHandler(IniHandlerSettings(ignore_comments=False), Paths.App.read_text(ini_path))

        exclude_patterns = ini.get_option_values('exclude_recursive', section_name='Include').get('Include', {})

        mod_manager = ModManager()
        mod_result = mod_manager.optimize_mods_folder(
            mods_path=Config.Active.Importer.importer_path / 'Mods',
            cache_path=Paths.App.Resources / 'Cache' / 'Ini Optimizer' / f'{self.metadata.package_name}.json',
            dry_run=False,
            use_cache=True,
            reset_cache=event.reset_cache,
            exclude_patterns=exclude_patterns.values() or ['DISABLED*'],
        )

        Events.Fire(Events.Application.StatusUpdate(status=L('optimizing_ini_files_in_folder', 'Optimizing INI files in {folder_name} folder...').format(folder_name='ShaderFixes')))

        shader_result = mod_manager.optimize_shaderfixes_folder(
            shaderfixes_path=Config.Active.Importer.importer_path / 'ShaderFixes',
            dry_run=False,
            exclude_patterns=exclude_patterns.values() or ['DISABLED*'],
        )

        if not event.silent:
            Events.Fire(Events.Application.Ready())
            self.show_optimization_results_notification(mod_result, shader_result)

    def show_optimization_results_notification(self, mod_result, shader_result):
        results = []
        if mod_result.disabled_mods_count:
            results.append(L('optimization_results_disabled_mods', 'Disabled {disabled_mods_count} mods.').format(
                disabled_mods_count=mod_result.disabled_mods_count,
            ))
        if mod_result.disabled_files_count or shader_result.disabled_files_count:
            results.append(
                L('optimization_results_disabled_files', 'Disabled {disabled_files_count} INI files.').format(
                    disabled_files_count=mod_result.disabled_files_count + shader_result.disabled_files_count,
                ))
        if mod_result.edited_files_count:
            results.append(L('optimization_results_edited_lines',
                             'Edited {edited_lines_count} lines in {edited_files_count} INI files.').format(
                edited_files_count=mod_result.edited_files_count,
                edited_lines_count=mod_result.edited_lines_count,
            ))

        if results:
            message = L('message_text_optimization_results', """
                Successfully introduced following optimizations:
                
                {optimization_results:md_list}
    
                Check out {log_link} for more details.
            """).format(
                optimization_results=results,
                log_link=f'<a href="file:///{Paths.App.Root / "XXMI Launcher Log.txt"}">XXMI Launcher Log.txt</a>',
            )
        else:
            message = L('message_text_optimization_no_results', "All supported optimizations are already applied!")

        Events.Call(Events.Application.ShowInfo(
            modal=True,
            title=L('message_title_optimization_results', 'Optimization Results'),
            message=message,
        ))

    def run_pre_launch(self, launch_context: LaunchContext):
        # Ensure package integrity
        self.validate_package_files()

        # Execute commands from XXMI command file
        xxmi_cmd_handler = ModelImporterCommandFileHandler(Config.Active.Importer.importer_path / 'Core' / 'auto_update.xcmd')
        xxmi_cmd_handler.execute_command_section(ModelImporterCommandFileSection.PreLaunch)

    def reg_search_game_folders(self, game_exe_files: list[str]):
        paths = []

        reg_key_paths = [
            (winreg.HKEY_CURRENT_USER, 'SOFTWARE\\Classes\\Local Settings\\Software\\Microsoft\\Windows\\Shell\\MuiCache'),
            (winreg.HKEY_CURRENT_USER, 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FeatureUsage\\AppSwitched'),
            (winreg.HKEY_CURRENT_USER, 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FeatureUsage\\ShowJumpView'),
        ]

        for (key_type, sub_key) in reg_key_paths:
            try:
                with winreg.OpenKey(key_type, sub_key, 0, winreg.KEY_READ) as reg_key:
                    i = 0
                    while True:
                        try:
                            value_name, value_data, value_type = winreg.EnumValue(reg_key, i)
                            for game_exe in game_exe_files:
                                if game_exe in value_name:
                                    parts = value_name.split(game_exe)
                                    path = Path(parts[0])
                                    if path not in paths:
                                        paths.append(path)
                                        log.debug(f'Game folder candidate found in registry: {path}')
                                    break
                            i += 1
                        except OSError:
                            break
            except Exception:
                continue

        return paths

    def autodetect_game_folders(self) -> list[Path]:
        paths = self.reg_search_game_folders(Config.Active.Importer.game_exe_names)

        for file_path_str, search_patterns in self.autodetect_files.items():

            patterns = [self.autodetect_patterns[x] for x in search_patterns]

            if file_path_str == '{HOYOPLAY}':
                paths += self.get_paths_from_hoyoplay(patterns, Config.Active.Importer.game_folder_children)
                continue

            file_path = Path(file_path_str.replace('{APPDATA}', str(Path(os.getenv('APPDATA')).parent)))
            paths += self.find_paths_in_file(file_path, patterns, Config.Active.Importer.game_folder_children)

        paths += [Path(x) for x in self.autodetect_known_paths]

        return paths

    def validate_package_files(self):
        ini_path = Config.Active.Importer.importer_path / 'd3dx.ini'
        if not ini_path.exists():
            user_requested_restore = Events.Call(Events.Application.ShowError(
                modal=True,
                confirm_text=L('message_button_restore', 'Restore'),
                cancel_text=L('message_button_cancel', 'Cancel'),
                message=L('message_text_model_importer_installation_damaged', """
                    {importer} installation is damaged!
                    Details: Missing critical file: {file_name}!
                    Would you like to restore {importer} automatically?
                """).format(importer=Config.Launcher.active_importer, file_name=ini_path.name),
            ))

            if not user_requested_restore:
                raise ValueError(L('model_importer_missing_critical_file', 'Missing critical file: {file_name}!').format(file_name=ini_path.name))

            Events.Fire(Events.Application.Update(no_thread=True, force=True, reinstall=True, packages=[self.metadata.package_name]))

        Paths.verify_path(Config.Active.Importer.importer_path / 'Mods')

    def initialize_backup(self):
        backup_name = self.metadata.package_name + ' ' + datetime.now().strftime('%Y-%m-%d %H-%M-%S')
        self.backups_path = Paths.App.Backups / backup_name

    def backup(self, file_path: Path):
        if not file_path.exists():
            return
        Paths.verify_path(self.backups_path)
        shutil.copy2(file_path, self.backups_path / file_path.name)

    def restore(self, file_path: Path):
        backup_path = self.backups_path / file_path.name
        if not backup_path.exists():
            return
        shutil.copy2(backup_path, file_path)

    def create_shortcut(self):
        pythoncom.CoInitialize()
        with winshell.shortcut(str(Path(winshell.desktop()) / f'{Config.Launcher.active_importer} Quick Start.lnk')) as link:
            link.path = str(Path(sys.executable))
            link.description = str(L('model_importer_shortcut_description',
                'Start game with {importer} and skip launcher load'
            ).format(importer=Config.Launcher.active_importer))
            link.working_directory = str(Paths.App.Resources / 'Bin')
            link.arguments = f'--nogui --xxmi {Config.Launcher.active_importer}'

            ico_file_name = f'{Config.Launcher.active_importer}.ico'
            ico_file_paths = [
                Config.Config.theme_path / 'Shortcuts' / ico_file_name,
                Paths.App.Themes / 'Default' / 'Shortcuts' / ico_file_name,
            ]
            for ico_path in ico_file_paths:
                if ico_path.is_file():
                    link.icon_location = (str(ico_path), 0)
                    break

        Config.Active.Importer.shortcut_deployed = True

    def get_paths_from_hoyoplay(self, patterns: re.Pattern | list[re.Pattern], known_children: list[str] = None):
        hoyoplay_path = Path(os.getenv('APPDATA')).parent / 'Roaming' / 'Cognosphere' / 'HYP'
        paths = []
        if hoyoplay_path.is_dir():
            for root, dirs, files in hoyoplay_path.walk():
                for file in files:
                    if file == 'gamedata.dat':
                        file_path = root / file
                        paths += self.find_paths_in_file(file_path, patterns, known_children)
        return paths

    @staticmethod
    def is_epic_hoyoplay_installation(game_exe_path: Path) -> bool:
        epic_launcher_path = game_exe_path.parent.parent.parent / "launcher_epic.exe"

        if epic_launcher_path.is_file():
            return True

        config_path = game_exe_path.with_name("config.ini")

        Events.Fire(Events.PathManager.VerifyFileAccess(path=config_path, write=True))

        with open(config_path, 'r', encoding='utf-8') as f:
            for line in f:
                result = line.split('=')

                if len(result) != 2:
                    continue

                if "epic" in result[1].lower():
                    return True

        return False

    def find_paths_in_file(self, file_path: Path, patterns: re.Pattern | list[re.Pattern], known_children: list[str] = None):
        paths = []
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                data = f.read()
                if isinstance(patterns, re.Pattern):
                    patterns = [patterns]
                if known_children is None:
                    known_children = []
                for pattern in patterns:
                    result = pattern.findall(data)
                    for string in result:
                        for child in known_children:
                            pos = string.rfind(child)
                            if pos != -1:
                                string = string[:pos]
                        path = Path(string)
                        if path not in paths:
                            paths.append(path)
        except Exception as e:
            log.debug(f'Failed to parse path from {file_path}:')
            log.exception(e)
        return paths

    def uninstall(self):
        log.debug(f'Uninstalling package {self.metadata.package_name}...')

        if self.package_path.is_dir():
            log.debug(f'Removing {self.package_path}...')
            shutil.rmtree(self.package_path)

        shortcut_path = Path(winshell.desktop()) / f'{self.metadata.package_name} Quick Start.lnk'
        if shortcut_path.is_file():
            log.debug(f'Removing {shortcut_path}...')
            shortcut_path.unlink()


class Version:
    def __init__(self, ini_path, pattern = r'^global \$version = (\d+)\.*(\d)(\d*)'):
        self.ini_path = ini_path
        self.version = None
        self.parse_version(pattern)

    def parse_version(self, pattern):
        Events.Fire(Events.PathManager.VerifyFileAccess(path=self.ini_path, write=False))

        with open(self.ini_path, 'r', encoding='utf-8') as f:

            version_pattern = re.compile(pattern)

            for line in f.readlines():

                result = version_pattern.findall(line)

                if len(result) != 1:
                    continue

                result = list(result[0])

                if len(result) == 2:
                    result.append(0)

                if len(result) != 3:
                    raise ValueError(L('error_malformed_model_importer_version', 'Malformed {importer} version!').format(importer=Config.Launcher.active_importer))

                self.version = result

                return

        raise ValueError(L('error_model_importer_version_not_found', 'Failed to locate {importer} version!').format(importer=Config.Launcher.active_importer))

    def __str__(self) -> str:
        return f'{self.version[0]}.{self.version[1]}.{self.version[2]}'

    def as_float(self):
        return float(f'{self.version[0]}.{self.version[1]}{self.version[2]}')

    def as_ints(self):
        return [map(int, self.version)]
