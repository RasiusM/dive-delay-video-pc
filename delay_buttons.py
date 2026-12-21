import logging
import os
import threading
import tkinter as tk

try:
    from obsws_python import ReqClient
except ImportError:  # pragma: no cover
    ReqClient = None
    from obsws_python import obsws

# === CONFIG ===
HOST = "127.0.0.1"
PORT = 4455
PASSWORD = ""  # set if needed
MAX_FAILED_CONNECTIONS = 5
SOURCE_NAME = "WebCamera"
FILTER_NAME = "Delay2"  # exact name in OBS
SECOND_FILTER_NAME = "DelayMain"  # second delay filter to enable/disable
STEP_MS = 1000
REFRESH_MS = 1000
DISPLAY_OFFSET_MS = 20000
MAX_DELAY_MS = 20000
TOPMOST_REASSERT_MS = 5000
SCENE_A = "ClockScene"
SCENE_B = "DelayVideo"
TEXT_SCENE_NAME = "ClockScene"
TEXT_SOURCE_NAME = "DelayValue"
REC_FILTER = "RecordDelayedClip"


def ensure_single_instance():
    lock_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".delay_buttons.lock")
    lock_file = open(lock_path, "w")
    if os.name == "nt":
        import msvcrt

        try:
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit("Another instance is already running.")
    else:
        import fcntl

        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("Another instance is already running.")
    return lock_file


class ObsDelayController:
    def __init__(self):
        self._client = None
        self._lock = threading.Lock()
        self._call_lock = threading.Lock()

    def connect(self) -> None:
        with self._lock:
            if self._client is not None:
                return
            try:
                if ReqClient is not None:
                    client = ReqClient(host=HOST, port=PORT, password=PASSWORD, timeout=3)
                    self._client = client
                else:
                    client = obsws(host=HOST, port=PORT, password=PASSWORD, timeout=3)
                    client.connect()
                    self._client = client
            except ConnectionRefusedError:
                logging.error("OBS WebSocket connection refused. Is OBS running and WebSocket enabled?")
                self._client = None
                raise

    def disconnect(self) -> None:
        with self._lock:
            if self._client is None:
                return
            try:
                if hasattr(self._client, "disconnect"):
                    self._client.disconnect()
                elif hasattr(self._client, "close"):
                    self._client.close()
            finally:
                self._client = None

    def _ensure_connected(self) -> None:
        if self._client is None:
            self.connect()

    def get_delay_state(self) -> tuple[int, bool]:
        self._ensure_connected()

        if self._client is None:
            raise ConnectionRefusedError("OBS WebSocket not connected")

        if ReqClient is not None:
            result = self._client.get_source_filter(SOURCE_NAME, FILTER_NAME)
        else:
            result = self._call("get_source_filter", source_name=SOURCE_NAME, filter_name=FILTER_NAME)
        settings = getattr(result, "filter_settings", {}) or {}
        enabled = bool(getattr(result, "filter_enabled", None))
        if not enabled:
            enabled = bool(getattr(result, "filterEnabled", False))
        return int(settings.get("delay_ms", 0)), enabled

    def get_delay_ms(self) -> int:
        delay_ms, _ = self.get_delay_state()
        return delay_ms

    def set_delay_ms(self, value_ms: int) -> None:
        self._ensure_connected()
        if ReqClient is not None:
            self._client.set_source_filter_settings(SOURCE_NAME, FILTER_NAME, {"delay_ms": int(value_ms)})
        else:
            self._call(
                "set_source_filter_settings",
                source_name=SOURCE_NAME,
                filter_name=FILTER_NAME,
                filter_settings={"delay_ms": int(value_ms)},
            )

    def enable_delay_filters(self, enabled: bool) -> None:
        self._ensure_connected()
        if self._client is None:
            return
        for filter_name in (FILTER_NAME, SECOND_FILTER_NAME):
            if ReqClient is not None:
                self._client.set_source_filter_enabled(SOURCE_NAME, filter_name, enabled)
            else:
                self._call(
                    "set_source_filter_enabled",
                    source_name=SOURCE_NAME,
                    filter_name=filter_name,
                    filter_enabled=enabled,
                )

    def enable_record_filter(self, enabled: bool = True) -> None:
        self._ensure_connected()
        if self._client is None:
            return
        if ReqClient is not None:
            self._client.set_source_filter_enabled(SOURCE_NAME, REC_FILTER, enabled)
        else:
            self._call(
                "set_source_filter_enabled",
                source_name=SOURCE_NAME,
                filter_name=REC_FILTER,
                filter_enabled=enabled,
            )

    def toggle_record_filter(self) -> None:
        self._ensure_connected()
        if self._client is None:
            return
        if ReqClient is not None:
            result = self._client.get_source_filter(SOURCE_NAME, REC_FILTER)
        else:
            result = self._call("get_source_filter", source_name=SOURCE_NAME, filter_name=REC_FILTER)
        enabled = bool(getattr(result, "filter_enabled", None))
        if not enabled:
            enabled = bool(getattr(result, "filterEnabled", False))
        self.enable_record_filter(not enabled)

    def _call(self, method_name: str, **kwargs):
        with self._call_lock:
            method = getattr(self._client, method_name)
            try:
                return method(**kwargs)
            except TypeError:
                camel_kwargs = {self._to_camel(k): v for k, v in kwargs.items()}
                return method(**camel_kwargs)

    def toggle_scene(self) -> None:
        self._ensure_connected()
        if ReqClient is not None:
            current = self._client.get_current_program_scene()
            current_name = getattr(current, "scene_name", None) or getattr(current, "current_program_scene_name", "")
            next_name = SCENE_B if current_name == SCENE_A else SCENE_A
            self._client.set_current_program_scene(next_name)
        else:
            current = self._call("get_current_program_scene")
            current_name = getattr(current, "current_program_scene_name", "")
            next_name = SCENE_B if current_name == SCENE_A else SCENE_A
            try:
                self._call("set_current_program_scene", scene_name=next_name)
            except AttributeError:
                self._call("set_current_scene", scene_name=next_name)

    def set_delay_text(self, seconds: int, show: bool = False) -> None:
        self._ensure_connected()
        if self._client is None:
            return

        text_value = f"⏱{seconds}s"
        if ReqClient is not None:
            item = self._client.get_scene_item_id(TEXT_SCENE_NAME, TEXT_SOURCE_NAME)
            item_id = getattr(item, "scene_item_id", None) or getattr(item, "sceneItemId", None)
            if show and item_id is not None:
                self._client.set_scene_item_enabled(TEXT_SCENE_NAME, item_id, True)
            self._client.set_input_settings(TEXT_SOURCE_NAME, {"text": text_value}, True)
        else:
            item = self._call("get_scene_item_id", scene_name=TEXT_SCENE_NAME, source_name=TEXT_SOURCE_NAME)
            item_id = getattr(item, "scene_item_id", None) or getattr(item, "sceneItemId", None)
            if show and item_id is not None:
                self._call(
                    "set_scene_item_enabled",
                    scene_name=TEXT_SCENE_NAME,
                    scene_item_id=item_id,
                    scene_item_enabled=True,
                )
            self._call(
                "set_input_settings",
                input_name=TEXT_SOURCE_NAME,
                input_settings={"text": text_value},
                overlay=True,
            )

    def trigger_hotkey(self) -> None:
        return

    @staticmethod
    def _to_camel(value: str) -> str:
        parts = value.split("_")
        return parts[0] + "".join(p.title() for p in parts[1:])


class DelayButtonsUI:
    def __init__(self, controller: ObsDelayController):
        self.controller = controller
        self._drag_offset_x = 0
        self._drag_offset_y = 0
        self._failed_connections = 0
        self.root = tk.Tk()
        self.root.title("OBS Delay Control")
        self.root.configure(bg="#ffffff")
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.8)
        self.root.overrideredirect(True)
        self.root.resizable(False, False)

        self.button_font = ("Segoe UI", 20)
        self.label_font = ("Segoe UI", 18, "bold")

        self.root.after(0, self._build_ui)
        self.root.after(TOPMOST_REASSERT_MS, self._keep_on_top)

    def _build_ui(self):
        container = tk.Frame(self.root, bg="#ffffff")
        container.grid(row=0, column=0, padx=6, pady=6)
        container.bind("<ButtonPress-1>", self._start_move)
        container.bind("<B1-Motion>", self._do_move)
        self.root.bind("<ButtonPress-1>", self._start_move)
        self.root.bind("<B1-Motion>", self._do_move)

        self.value_var = tk.StringVar(value="---")
        self.label = tk.Label(
            container,
            textvariable=self.value_var,
            width=4,
            anchor="center",
            background="#ffffff",
            foreground="black",
            font=self.label_font,
        )
        self.label.grid(row=0, column=0, padx=(0, 6))

        self.root.after(0, lambda: self._create_buttons(container))

    def _create_buttons(self, container):
        self.btn_0 = tk.Label(container, text="0", width=3, font=self.button_font, bg="#ffffff", fg="black")
        self.btn_0.config(relief="ridge", bd=1)
        self.btn_0.grid(row=0, column=1, padx=2)
        self.btn_0.bind("<Button-1>", lambda e: self.set_delay_zero())

        self.btn_20 = tk.Label(container, text="20", width=3, font=self.button_font, bg="#ffffff", fg="black")
        self.btn_20.config(relief="ridge", bd=1)
        self.btn_20.grid(row=0, column=2, padx=2)
        self.btn_20.bind("<Button-1>", lambda e: self.set_delay_display(20))

        self.btn_25 = tk.Label(container, text="25", width=3, font=self.button_font, bg="#ffffff", fg="black")
        self.btn_25.config(relief="ridge", bd=1)
        self.btn_25.grid(row=0, column=3, padx=2)
        self.btn_25.bind("<Button-1>", lambda e: self.set_delay_display(25))

        self.btn_30 = tk.Label(container, text="30", width=3, font=self.button_font, bg="#ffffff", fg="black")
        self.btn_30.config(relief="ridge", bd=1)
        self.btn_30.grid(row=0, column=4, padx=2)
        self.btn_30.bind("<Button-1>", lambda e: self.set_delay_display(30))

        self.btn_35 = tk.Label(container, text="35", width=3, font=self.button_font, bg="#ffffff", fg="black")
        self.btn_35.config(relief="ridge", bd=1)
        self.btn_35.grid(row=0, column=5, padx=2)
        self.btn_35.bind("<Button-1>", lambda e: self.set_delay_display(35))

        self.btn_40 = tk.Label(container, text="40", width=3, font=self.button_font, bg="#ffffff", fg="black")
        self.btn_40.config(relief="ridge", bd=1)
        self.btn_40.grid(row=0, column=6, padx=2)
        self.btn_40.bind("<Button-1>", lambda e: self.set_delay_display(40))

        self.btn_scene = tk.Label(container, text="SW", width=3, font=self.button_font, bg="#ffffff", fg="black")
        self.btn_scene.config(relief="ridge", bd=1)
        self.btn_scene.grid(row=0, column=7, padx=(6, 0))
        self.btn_scene.bind("<Button-1>", lambda e: self.toggle_scene())

        self.btn_rec = tk.Label(container, text="", width=4, font=self.button_font, bg="#ffffff", fg="#ffffff")
        self.btn_rec.grid(row=0, column=8, padx=(6, 0))
        self.btn_rec.config(relief="ridge", bd=1)
        self.btn_rec.bind("<Button-1>", lambda e: self.enable_record_filter())

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._position_bottom_right()
        self._refresh_loop()

    def format_seconds(self, ms: int) -> str:
        display_ms = ms + DISPLAY_OFFSET_MS
        return f"{int(display_ms / 1000)}s"

    def display_seconds_value(self, ms: int) -> int:
        display_ms = ms + DISPLAY_OFFSET_MS
        return int(display_ms / 1000)

    def _start_move(self, event):
        self._drag_offset_x = event.x_root - self.root.winfo_x()
        self._drag_offset_y = event.y_root - self.root.winfo_y()

    def _do_move(self, event):
        x = event.x_root - self._drag_offset_x
        y = event.y_root - self._drag_offset_y
        self.root.geometry(f"+{x}+{y}")

    def _position_bottom_right(self):
        self.root.update_idletasks()
        window_width = self.root.winfo_width()
        window_height = self.root.winfo_height()
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = max(0, screen_width - window_width)
        y = max(0, screen_height - window_height)
        self.root.geometry(f"+{x}+{y}")
        self.root.deiconify()
        self.root.lift()
        logging.info("Screen %sx%s, window %sx%s, position +%s+%s", screen_width, screen_height, window_width, window_height, x, y)

    def _keep_on_top(self):
        if not self.root.winfo_exists():
            return
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.after(TOPMOST_REASSERT_MS, self._keep_on_top)

    def set_status(self, text: str) -> None:
        return

    def _run_in_thread(self, fn, on_success=None, on_error=None):
        def task():
            try:
                result = fn()
            except Exception as exc:  # pragma: no cover
                if isinstance(exc, ConnectionRefusedError):
                    logging.error("OBS WebSocket connection refused. Is OBS running and WebSocket enabled?")
                else:
                    logging.exception("OBS call failed")
                if on_error:
                    self.root.after(0, lambda exc=exc: on_error(exc))
                return
            if on_success:
                self.root.after(0, lambda: on_success(result))

        threading.Thread(target=task, daemon=True).start()

    def _refresh_loop(self):
        def do_refresh():
            return self.controller.get_delay_state()

        def on_success(result):
            ms, enabled = result
            if not enabled:
                self.value_var.set("0s")
            else:
                self.value_var.set(self.format_seconds(ms))
            self._failed_connections = 0
            self.root.after(REFRESH_MS, self._refresh_loop)

        def on_error(exc):
            self.value_var.set("---")
            self.controller.disconnect()
            self._handle_failure()
            if self._failed_connections >= MAX_FAILED_CONNECTIONS:
                return
            self.root.after(REFRESH_MS, self._refresh_loop)

        self._run_in_thread(do_refresh, on_success, on_error)

    def set_delay_display(self, seconds: int):
        def do_set():
            target_ms = max(0, min(MAX_DELAY_MS, (seconds * 1000) - DISPLAY_OFFSET_MS))
            self.controller.enable_delay_filters(True)
            self.controller.set_delay_ms(target_ms)
            self.controller.set_delay_text(seconds, show=True)
            return target_ms

        def on_success(ms):
            self.value_var.set(self.format_seconds(ms))
            self._failed_connections = 0

        def on_error(exc):
            self.value_var.set("---")
            self.controller.disconnect()
            self._handle_failure()

        self._run_in_thread(do_set, on_success, on_error)

    def set_delay_zero(self):
        def do_zero():
            self.controller.enable_delay_filters(False)
            self.controller.set_delay_ms(0)
            self.controller.set_delay_text(0, show=True)
            return 0

        def on_success(ms):
            self.value_var.set("0s")
            self._failed_connections = 0

        def on_error(exc):
            self.value_var.set("---")
            self.controller.disconnect()
            self._handle_failure()

        self._run_in_thread(do_zero, on_success, on_error)

    def toggle_scene(self):
        def do_toggle():
            self.controller.toggle_scene()

        self._run_in_thread(do_toggle, on_success=lambda _: self._reset_failures(), on_error=lambda exc: self._handle_failure())

    def trigger_hotkey(self):
        return

    def enable_record_filter(self):
        def do_enable():
            self.controller.toggle_record_filter()

        self._run_in_thread(do_enable, on_success=lambda _: self._reset_failures(), on_error=lambda exc: self._handle_failure())

    def _reset_failures(self):
        self._failed_connections = 0

    def _handle_failure(self):
        self._failed_connections += 1
        if self._failed_connections >= MAX_FAILED_CONNECTIONS:
            logging.error("Max failed connections reached. Exiting.")
            self.root.after(0, self.on_close)

    def on_close(self):
        self.controller.disconnect()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s: %(message)s", force=True)
    _lock = ensure_single_instance()
    controller = ObsDelayController()
    ui = DelayButtonsUI(controller)
    ui.run()
