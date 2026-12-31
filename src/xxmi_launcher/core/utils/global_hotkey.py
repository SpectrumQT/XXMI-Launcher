import ctypes
import logging
import os
import queue
import threading

from ctypes import wintypes

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000

VK_F5 = 0x74

# (display name, modifiers, virtual key, hotkey ID)
HOTKEY_DEFINITIONS = [
    ('Ctrl+Alt+M', MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord('M'), 0x4D4D),
    ('F5', MOD_NOREPEAT, VK_F5, 0x4D4E),
]


class GlobalHotkeyListener:
    """Listen for system-wide hotkeys (Ctrl+Alt+M / F5) to open Mod Manager in-game."""

    def __init__(self, hotkeys=None):
        self.hotkeys = list(hotkeys) if hotkeys is not None else list(HOTKEY_DEFINITIONS)
        self._queue: queue.Queue[bool] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._registered = False
        self.registered_hotkeys: list[str] = []
        self._active_ids: set[int] = set()

    @property
    def is_running(self) -> bool:
        return self._registered and self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        if os.name != 'nt' or not hasattr(ctypes, 'windll'):
            log.warning('Global hotkey is only supported on Windows')
            return False
        if self.is_running:
            return True
        self._stop_event.clear()
        self._ready_event.clear()
        self._registered = False
        self.registered_hotkeys = []
        self._active_ids = set()
        self._queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, name='GlobalHotkeyListener', daemon=True)
        self._thread.start()
        self._ready_event.wait(timeout=1.0)
        if not self._registered:
            log.warning('Failed to register any global hotkey for Mod Manager')
        return self._registered

    def stop(self):
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread_id = self._thread_id
            if thread_id:
                try:
                    ctypes.windll.user32.PostThreadMessageW(thread_id, WM_QUIT, 0, 0)
                except Exception:
                    log.exception('Failed to post quit message to hotkey thread')
            thread.join(timeout=1.0)
        self._registered = False
        self._thread = None
        self._thread_id = None
        self._active_ids = set()
        self.registered_hotkeys = []

    def poll(self) -> bool:
        triggered = False
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
            triggered = True
        return triggered

    def trigger(self):
        """Simulate a hotkey trigger for tests or other modules."""
        self._queue.put(True)

    def _run(self):
        registered_entries = []
        try:
            user32 = ctypes.windll.user32
            self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            for name, modifiers, vk, hotkey_id in self.hotkeys:
                if user32.RegisterHotKey(None, hotkey_id, modifiers, vk):
                    registered_entries.append((name, hotkey_id))
                    log.debug(f'Registered global hotkey {name}')
                else:
                    log.warning(f'Global hotkey {name} is already in use or unavailable; skipped')
            self._active_ids = {hotkey_id for _, hotkey_id in registered_entries}
            self.registered_hotkeys = [name for name, _ in registered_entries]
            self._registered = bool(registered_entries)
            self._ready_event.set()
            if not registered_entries:
                return

            msg = wintypes.MSG()
            try:
                while not self._stop_event.is_set():
                    result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if result <= 0:
                        break
                    if msg.message == WM_HOTKEY and msg.wParam in self._active_ids:
                        self._queue.put(True)
            finally:
                for _, hotkey_id in registered_entries:
                    try:
                        user32.UnregisterHotKey(None, hotkey_id)
                    except Exception:
                        log.exception('Failed to unregister global hotkey')
                self._registered = False
                self._active_ids = set()
        except Exception:
            log.exception('Global hotkey listener failed')
            self._ready_event.set()
