import json
import logging
import os
import re

from dataclasses import dataclass, field
from pathlib import Path

import core.path_manager as Paths

from core.utils.ini_handler import IniHandler, IniHandlerSettings

log = logging.getLogger(__name__)


SUPPORTED_IMPORTERS = {'ZZMI'}
GLOB_META_CHARS = set('*?[]`')
DISABLED_PREFIX = 'DISABLED'
DESKTOP_INI_NAME = 'desktop.ini'

# ZZMI character aliases: key is the display canonical name (matching structured folder naming),
# value is the list of matchable aliases. Used to recognize mod ownership in flat Mods/container
# directories; structured layouts take precedence.
CHARACTER_ALIASES: dict[str, list[str]] = {
    'Alice': ['alice'],
    'Burnice': ['burnice'],
    'caesar': ['caesar'],
    'Cissia': ['cissia'],
    'Claret': ['claret'],
    'eyelyn': ['eyelyn', 'evelyn', 'wilhelmina'],
    'Grace': ['grace'],
    'Jane': ['jane doe', 'janedoe', 'jane'],
    'Lucia_Nurse_Base': ['lucia_nurse_base', 'lucia'],
    'Lucy': ['lucy'],
    'lyn': ['dialyn'],
    'miyabi': ['miyabi'],
    'Nico': ['nicolea', 'nicole', 'nico'],
    'Norma': ['norma'],
    'Orphie': ['orphie'],
    'Piper': ['piper'],
    'promeia': ['promeia'],
    'Remielle': ['remielle'],
    'rina': ['rina', 'rinaswimsuit'],
    'Seed': ['seed'],
    'Sigrid': ['sigrid'],
    'SunBridge': ['sunbridge', 'sunbringer', 'lindverne'],
    'trigger': ['trigger'],
    'Velina': ['velina'],
    'ViviAn': ['vivian'],
    'Yanagi': ['yanagi'],
    'yao': ['astra yao', 'astra_yao', 'yao'],
    'yeShunGuang': ['yeshunguang', 'ye shunguang'],
    'Yidhari': ['yidhari'],
    'yixuan': ['yixuan'],
    'yuzuha': ['yuzuha'],
}


def _build_character_maps() -> tuple[dict[str, str], tuple[tuple[str, str], ...]]:
    exact: dict[str, str] = {}
    alias_list: list[tuple[str, str]] = []
    for canonical, aliases in CHARACTER_ALIASES.items():
        exact[canonical.casefold()] = canonical
        for alias in aliases:
            key = alias.casefold()
            exact.setdefault(key, canonical)
            alias_list.append((key, canonical))
    alias_list.sort(key=lambda item: len(item[0]), reverse=True)
    return exact, tuple(alias_list)


_CHARACTER_EXACT_MAP, _CHARACTER_ALIAS_PATTERNS = _build_character_maps()


def _match_character(text: str) -> str:
    if not text:
        return ''
    normalized = text.casefold()
    for alias, canonical in _CHARACTER_ALIAS_PATTERNS:
        if len(alias) <= 4:
            if normalized.startswith(alias) or re.search(
                rf'(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])', normalized
            ):
                return canonical
        elif alias in normalized:
            return canonical
    return ''


@dataclass
class ModEntry:
    key: str
    name: str
    path: Path
    character: str
    character_recognized: bool
    is_dir: bool = True
    enabled: bool = True
    ini_active: int = 0
    ini_total: int = 0
    disk_disabled: bool = False
    requires_rename: bool = False

    @property
    def is_renamed(self) -> bool:
        return self.path.name != self.name


@dataclass
class ApplyResult:
    applied: bool = False
    skipped_reason: str = ''
    warnings: list[str] = field(default_factory=list)
    renamed: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)


def _is_valid_ini(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() == '.ini' and path.name.lower() != DESKTOP_INI_NAME


def _is_disabled_name(name: str) -> bool:
    return name.lower().startswith(DISABLED_PREFIX.lower())


def canonical_mod_name(name: str) -> str:
    # Strip the DISABLED prefix and separators to recover the original mod name
    if _is_disabled_name(name):
        rest = name[len(DISABLED_PREFIX):]
        stripped = rest.lstrip(' _-')
        if stripped:
            return stripped
    return name


def _is_active_ini(path: Path, mod_root: Path) -> bool:
    rel = path.relative_to(mod_root)
    return not any(_is_disabled_name(part) for part in rel.parts)


def _has_direct_valid_ini(directory: Path) -> bool:
    try:
        return any(_is_valid_ini(child) for child in directory.iterdir() if child.is_file())
    except OSError:
        return False


def _has_any_valid_ini(directory: Path) -> bool:
    if directory.is_file():
        return _is_valid_ini(directory)
    for _, _, filenames in os.walk(directory):
        for filename in filenames:
            if filename.lower().endswith('.ini') and filename.lower() != DESKTOP_INI_NAME:
                return True
    return False


def _collect_namespaces(root: Path, max_files: int = 8) -> str:
    files: list[Path] = []
    if root.is_file():
        if _is_valid_ini(root):
            files = [root]
    else:
        for dirpath, _, filenames in os.walk(root):
            for filename in filenames:
                path = Path(dirpath) / filename
                if not _is_valid_ini(path):
                    continue
                if not _is_active_ini(path, root):
                    continue
                files.append(path)
                if len(files) >= max_files:
                    break
            if len(files) >= max_files:
                break

    namespaces: list[str] = []
    for path in files[:max_files]:
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as fh:
                chunk = fh.read(8192)
        except OSError:
            continue
        for match in re.finditer(r'(?im)^\s*namespace\s*=\s*(.+?)\s*$', chunk):
            namespaces.append(match.group(1))
    return ' '.join(namespaces)


def _collect_inis(root: Path) -> tuple[int, int]:
    total = 0
    active = 0
    if root.is_file():
        if _is_valid_ini(root):
            total = 1
            active = 1 if not _is_disabled_name(root.name) else 0
        return active, total

    for dirpath, dirnames, filenames in os.walk(root):
        for filename in filenames:
            path = Path(dirpath) / filename
            if not _is_valid_ini(path):
                continue
            total += 1
            if _is_active_ini(path, root):
                active += 1
    return active, total


def _has_glob_meta(name: str) -> bool:
    return any(ch in GLOB_META_CHARS for ch in name)


def _is_subpath(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


class ModConfigManager:
    def __init__(
        self,
        importer_id: str,
        mods_path: Path,
        d3dx_ini_path: Path | None = None,
        config_path: Path | None = None,
    ):
        self.importer_id = importer_id
        self.mods_path = Path(mods_path)
        self.d3dx_ini_path = Path(d3dx_ini_path) if d3dx_ini_path else None
        self.config_path = Path(config_path) if config_path else self.default_config_path(importer_id)

        self.config: dict = self._default_config()
        self.entries: list[ModEntry] = []

    @staticmethod
    def default_config_path(importer_id: str) -> Path:
        return Paths.App.Resources / 'Mod Config' / f'{importer_id}.json'

    @staticmethod
    def _default_config() -> dict:
        return {
            'version': 1,
            'importer': '',
            'mods': {},
            'managed_excludes': [],
            'renamed_disabled': {},
            'character_overrides': {},
        }

    # region Config load/save

    def load_config(self) -> dict:
        config = self._default_config()
        if self.config_path.is_file():
            try:
                data = json.loads(Paths.App.read_text(self.config_path))
                if isinstance(data, dict):
                    config['version'] = data.get('version', 1)
                    config['importer'] = data.get('importer', self.importer_id)
                    if isinstance(data.get('mods'), dict):
                        config['mods'] = data['mods']
                    if isinstance(data.get('managed_excludes'), list):
                        config['managed_excludes'] = [str(x) for x in data['managed_excludes']]
                    if isinstance(data.get('renamed_disabled'), dict):
                        config['renamed_disabled'] = data['renamed_disabled']
                    if isinstance(data.get('character_overrides'), dict):
                        config['character_overrides'] = data['character_overrides']
            except Exception:
                log.exception(f'Failed to load mod config {self.config_path}')
                config = self._default_config()
        config['importer'] = self.importer_id
        self.config = config
        return config

    def save_config(self) -> None:
        Paths.verify_path(self.config_path.parent)
        Paths.App.write_file(
            self.config_path,
            json.dumps(self.config, indent=2, ensure_ascii=False),
        )

    # endregion

    # region Scanning and grouping

    def scan(self) -> list[ModEntry]:
        self.load_config()
        if not self.mods_path.is_dir():
            # Keep existing config when Mods folder is missing to avoid losing user settings
            self.entries = []
            return self.entries

        entries: list[ModEntry] = []
        for top in sorted(self.mods_path.iterdir(), key=lambda p: p.name.casefold()):
            if top.name.lower() == DESKTOP_INI_NAME:
                continue
            if top.is_file():
                # Treat a standalone ini under Mods root as one mod; infer character from filename/namespace
                if _is_valid_ini(top):
                    canonical = canonical_mod_name(top.name)
                    character = _match_character(canonical)
                    if not character:
                        character = _match_character(_collect_namespaces(top))
                    entries.append(self._make_entry(
                        canonical=canonical,
                        path=top,
                        character=character,
                        character_recognized=bool(character),
                        is_dir=False,
                    ))
                continue
            if top.is_dir():
                self._scan_dir(top, entries)

        # Apply user-specified character overrides (overrides auto-detection; empty string forces unrecognized)
        overrides = self.config.get('character_overrides', {})
        if isinstance(overrides, dict):
            for entry in entries:
                if entry.key in overrides:
                    value = overrides.get(entry.key)
                    value = str(value).strip() if value is not None else ''
                    entry.character = value
                    entry.character_recognized = bool(value)

        self.entries = entries
        self._reconcile()
        self._mark_rename_requirements()
        return self.entries

    def set_character_override(self, entry: ModEntry, character: str) -> None:
        """Manually assign a mod's character; an empty string forces it to unrecognized."""
        character = (character or '').strip()
        entry.character = character
        entry.character_recognized = bool(character)
        overrides = self.config.get('character_overrides')
        if not isinstance(overrides, dict):
            overrides = {}
            self.config['character_overrides'] = overrides
        overrides[entry.key] = character

    def _scan_dir(self, directory: Path, entries: list[ModEntry]) -> None:
        exact_character = _CHARACTER_EXACT_MAP.get(directory.name.casefold())

        if exact_character is not None:
            # Structured character directory: if it directly contains ini files, the directory itself is one mod (e.g. Lucia_Nurse_Base)
            if _has_direct_valid_ini(directory):
                entries.append(self._make_entry(
                    canonical=canonical_mod_name(directory.name),
                    path=directory,
                    character=exact_character,
                    character_recognized=True,
                    is_dir=True,
                ))
                return

            # Otherwise each direct subdirectory is one mod package (its whole subtree belongs to that mod)
            for child in sorted(directory.iterdir(), key=lambda p: p.name.casefold()):
                if not child.is_dir():
                    continue
                ini_active, ini_total = _collect_inis(child)
                if ini_total == 0:
                    continue
                entries.append(self._make_entry(
                    canonical=canonical_mod_name(child.name),
                    path=child,
                    character=exact_character,
                    character_recognized=True,
                    is_dir=True,
                    ini_active=ini_active,
                    ini_total=ini_total,
                ))
            return

        # Flat mod package: directory directly contains ini files
        if _has_direct_valid_ini(directory):
            canonical = canonical_mod_name(directory.name)
            character = _match_character(canonical)
            if not character:
                character = _match_character(_collect_namespaces(directory))
            entries.append(self._make_entry(
                canonical=canonical,
                path=directory,
                character=character,
                character_recognized=bool(character),
                is_dir=True,
            ))
            return

        # Wrapper mod package (ini files deeper inside) or renamed disabled mod package:
        # treat the whole directory as one mod package when its name matches a character,
        # to avoid splitting internal parts
        canonical = canonical_mod_name(directory.name)
        name_character = _match_character(canonical)
        if name_character or _is_disabled_name(directory.name):
            if _has_any_valid_ini(directory):
                ini_active, ini_total = _collect_inis(directory)
                character = name_character
                if not character:
                    character = _match_character(_collect_namespaces(directory))
                entries.append(self._make_entry(
                    canonical=canonical,
                    path=directory,
                    character=character,
                    character_recognized=bool(character),
                    is_dir=True,
                    ini_active=ini_active,
                    ini_total=ini_total,
                ))
            return

        # Container directory (e.g. stableMods / custom category folder): recurse into subdirectories
        for child in sorted(directory.iterdir(), key=lambda p: p.name.casefold()):
            if not child.is_dir():
                continue
            if not _has_any_valid_ini(child):
                continue
            self._scan_dir(child, entries)

    def _make_entry(
        self,
        canonical: str,
        path: Path,
        character: str,
        character_recognized: bool,
        is_dir: bool,
        ini_active: int | None = None,
        ini_total: int | None = None,
    ) -> ModEntry:
        if ini_active is None or ini_total is None:
            ini_active, ini_total = _collect_inis(path)
        # Key is the canonical path relative to Mods (without DISABLED prefix), decoupled from character ownership
        parts = list(path.relative_to(self.mods_path).parts)
        if parts:
            parts[-1] = canonical_mod_name(parts[-1])
        key = '/'.join(parts)
        return ModEntry(
            key=key,
            name=canonical,
            path=path,
            character=character,
            character_recognized=character_recognized,
            is_dir=is_dir,
            ini_active=ini_active,
            ini_total=ini_total,
            disk_disabled=_is_disabled_name(path.name),
        )

    def _reconcile(self) -> None:
        configured: dict = self.config.get('mods', {})

        groups: dict[str, list[ModEntry]] = {}
        standalone: list[ModEntry] = []
        for entry in self.entries:
            if entry.character_recognized:
                groups.setdefault(entry.character, []).append(entry)
            else:
                standalone.append(entry)

        new_mods: dict = {}

        for character, group in groups.items():
            known_entries = [e for e in group if e.key in configured]
            had_config = len(known_entries) > 0
            has_enabled = any(bool(configured[e.key].get('enabled', False)) for e in known_entries)

            for entry in group:
                if entry.key in configured:
                    entry.enabled = bool(configured[entry.key].get('enabled', False))
                elif not had_config:
                    # First scan for this character: enable by default only when there is a single mod; multiple mods need user choice
                    entry.enabled = len(group) == 1
                else:
                    # New mod: enable by default only if no mod for this character is enabled yet to avoid conflicts
                    entry.enabled = not has_enabled
                    if entry.enabled:
                        has_enabled = True

            for entry in group:
                # Do not force-enable when the directory was disabled externally (by user/optimizer) with a DISABLED prefix
                if entry.disk_disabled and not self._is_managed_rename(entry):
                    entry.enabled = False

            # Mutual exclusion per character: keep only one enabled even if config was edited manually
            enabled_entries = [e for e in group if e.enabled]
            if len(enabled_entries) > 1:
                for entry in enabled_entries[1:]:
                    entry.enabled = False
                    log.warning(
                        f'Multiple enabled mods for character {character}, keeping {enabled_entries[0].key}'
                    )

            for entry in group:
                new_mods[entry.key] = {
                    'character': entry.character,
                    'enabled': entry.enabled,
                }

        for entry in standalone:
            if entry.key in configured:
                entry.enabled = bool(configured[entry.key].get('enabled', False))
            else:
                entry.enabled = True
            if entry.disk_disabled and not self._is_managed_rename(entry):
                entry.enabled = False
            new_mods[entry.key] = {
                'character': entry.character,
                'enabled': entry.enabled,
            }

        # Remove mods that no longer exist on disk
        self.config['mods'] = dict(sorted(new_mods.items(), key=lambda item: item[0].casefold()))

        known_keys = {e.key for e in self.entries}
        if isinstance(self.config.get('renamed_disabled'), dict):
            self.config['renamed_disabled'] = {
                k: v for k, v in self.config['renamed_disabled'].items() if k in known_keys
            }
        if isinstance(self.config.get('character_overrides'), dict):
            self.config['character_overrides'] = {
                k: v for k, v in self.config['character_overrides'].items() if k in known_keys
            }

    def _is_managed_rename(self, entry: ModEntry) -> bool:
        renamed = self.config.get('renamed_disabled', {})
        return isinstance(renamed, dict) and renamed.get(entry.key) == entry.path.name

    def _mark_rename_requirements(self) -> None:
        # Collect all directory and ini names under Mods to detect exclude_recursive component name collisions
        components: dict[str, list[Path]] = {}
        if self.mods_path.is_dir():
            for dirpath, dirnames, filenames in os.walk(self.mods_path):
                parent = Path(dirpath)
                for name in dirnames:
                    components.setdefault(name.casefold(), []).append(parent / name)
                for name in filenames:
                    path = parent / name
                    if _is_valid_ini(path):
                        components.setdefault(name.casefold(), []).append(path)

        for entry in self.entries:
            bad = _has_glob_meta(entry.name) or _has_glob_meta(entry.path.name)
            if not bad:
                for path in components.get(entry.name.casefold(), []):
                    if path == entry.path:
                        continue
                    if entry.is_dir and _is_subpath(path, entry.path):
                        continue
                    bad = True
                    break
            entry.requires_rename = bad

    # endregion

    # region Apply config

    def _rename_entry(self, entry: ModEntry, new_name: str, result: ApplyResult) -> bool:
        new_path = entry.path.parent / new_name
        if new_path == entry.path:
            return True
        if new_path.exists():
            warning = f'Cannot rename {entry.path} to {new_name}: target already exists'
            log.warning(warning)
            result.warnings.append(warning)
            return False
        try:
            Paths.App.rename_path(entry.path, new_path)
        except Exception as e:
            warning = f'Failed to rename {entry.path} to {new_name}: {e}'
            log.exception(warning)
            result.warnings.append(warning)
            return False
        entry.path = new_path
        entry.disk_disabled = _is_disabled_name(new_name)
        result.renamed.append(f'{entry.key} -> {new_name}')
        return True

    def apply(self, old_managed_excludes: list[str] | None = None) -> ApplyResult:
        """Persist current entries/config: fallback renames + update d3dx.ini + save config."""
        result = ApplyResult()
        if old_managed_excludes is None:
            old_managed_excludes = list(self.config.get('managed_excludes', []))

        patterns: list[str] = []
        new_renamed: dict[str, str] = {}

        for entry in self.entries:
            if entry.enabled:
                if entry.path.name != entry.name:
                    if not self._rename_entry(entry, entry.name, result):
                        entry.enabled = False

        for entry in self.entries:
            if entry.enabled:
                continue

            if entry.requires_rename:
                target_name = entry.path.name
                if not _is_disabled_name(target_name):
                    target_name = f'{DISABLED_PREFIX}_{target_name}'
                    if not self._rename_entry(entry, target_name, result):
                        if not _has_glob_meta(entry.name):
                            patterns.append(entry.name)
                        continue
                new_renamed[entry.key] = entry.path.name
            else:
                if entry.path.name != entry.name:
                    # Already has DISABLED prefix; excluded by the static DISABLED* rule
                    new_renamed[entry.key] = entry.path.name
                else:
                    patterns.append(entry.name)

        patterns = sorted(set(patterns), key=str.casefold)

        for entry in self.entries:
            if entry.key in self.config['mods']:
                self.config['mods'][entry.key]['enabled'] = entry.enabled
                self.config['mods'][entry.key]['character'] = entry.character

        self.config['renamed_disabled'] = new_renamed
        self.config['managed_excludes'] = patterns

        if self.d3dx_ini_path is not None:
            self._apply_d3dx_ini(old_managed_excludes, patterns, result)

        self.save_config()
        result.excluded = patterns
        result.applied = True
        return result

    def _apply_d3dx_ini(self, old_patterns: list[str], new_patterns: list[str], result: ApplyResult) -> None:
        ini_path = self.d3dx_ini_path
        if not ini_path.is_file():
            result.skipped_reason = 'd3dx.ini not found'
            result.warnings.append(result.skipped_reason)
            return

        ini = IniHandler(IniHandlerSettings(ignore_comments=False), Paths.App.read_text(ini_path))
        if ini.get_section('Include') is None:
            result.skipped_reason = 'd3dx.ini has no [Include] section'
            result.warnings.append(result.skipped_reason)
            return

        include_recursive = ini.get_option_values('include_recursive', section_name='Include').get('Include', {})
        if not any('mods' in str(v).strip().strip('"').lower() for v in include_recursive.values()):
            result.skipped_reason = 'd3dx.ini has no include_recursive = Mods'
            result.warnings.append(result.skipped_reason)
            return

        # Remove both old and new pattern lines to avoid duplicate lines when config state is stale
        for pattern in sorted(set(old_patterns) | set(new_patterns), key=str.casefold):
            ini.remove_option('exclude_recursive', section_name='Include', option_value=pattern)

        for pattern in new_patterns:
            ini.set_option('Include', 'exclude_recursive', pattern, overwrite=False)

        if ini.is_modified():
            Paths.App.write_file(ini_path, ini.to_string())

    # endregion

    def sync(self) -> ApplyResult:
        """Called at startup: rescan and apply saved configuration."""
        self.load_config()
        if not self.mods_path.is_dir():
            reason = f'Mods folder not found: {self.mods_path}'
            log.warning(reason)
            return ApplyResult(skipped_reason=reason, warnings=[reason])
        old_managed = list(self.config.get('managed_excludes', []))
        self.scan()
        return self.apply(old_managed_excludes=old_managed)
