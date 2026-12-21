import obspython as obs
import subprocess
import os
import tempfile
import shutil
import json

# ----------------------------
# Configurable parameters
# ----------------------------
rotation_angle = 90  # default rotation angle in degrees
folder1 = ""         # first recordings folder
folder2 = ""         # second recordings folder (optional)
hotkey_id = None

# ----------------------------
# Logging helper
# ----------------------------
def log(msg):
    obs.script_log(obs.LOG_INFO, msg)

# ----------------------------
# Subprocess helper (silent on Windows)
# ----------------------------
def _subprocess_kwargs():
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "startupinfo": startupinfo,
        "creationflags": subprocess.CREATE_NO_WINDOW
    }

# ----------------------------
# Video processing
# ----------------------------
def get_resolution(path):
    """Return (width, height) using ffprobe"""
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "json",
            path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, **_subprocess_kwargs())
        data = json.loads(result.stdout)
        w = data["streams"][0]["width"]
        h = data["streams"][0]["height"]
        return int(w), int(h)
    except Exception as e:
        log(f"[RotateRecordings] Failed to get resolution for {path}: {e}")
        return None, None

def run_ffmpeg_rotate(input_path, angle):
    """Rotate video file in place using FFmpeg"""
    if angle == 90:
        filter_expr = "transpose=1"
    elif angle == 180:
        filter_expr = "transpose=2,transpose=2"
    elif angle == 270:
        filter_expr = "transpose=2"
    else:
        log(f"[RotateRecordings] Unsupported rotation angle: {angle}")
        return

    tmp_fd, tmp_name = tempfile.mkstemp(suffix=".tmp.mp4")
    os.close(tmp_fd)

    cmd = [
        "ffmpeg", "-y",
        "-i", input_path,
        "-vf", filter_expr,
        "-c:v", "h264_qsv",
        "-preset", "veryfast",
        "-c:a", "copy",
        tmp_name
    ]
    log(f"[RotateRecordings] Rotating {os.path.basename(input_path)} by {angle}°...")
    try:
        subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **_subprocess_kwargs()
        )
        shutil.move(tmp_name, input_path)
        log(f"[RotateRecordings] ✅ Done: {input_path}")
    except Exception as e:
        log(f"[RotateRecordings] ❌ Error rotating {input_path}: {e}")
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

def rotate_recordings_in_folder(folder):
    if not folder or not os.path.isdir(folder):
        log(f"[RotateRecordings] Folder not found: {folder}")
        return

    log(f"[RotateRecordings] Processing folder: {folder}")
    for fname in os.listdir(folder):
        if fname.lower().endswith((".mp4", ".mkv", ".mov", ".ts", ".flv")):
            fullpath = os.path.join(folder, fname)
            w, h = get_resolution(fullpath)
            if not w or not h:
                continue
            if (1909 < w < 1931 and 1069 < h < 1091):
                run_ffmpeg_rotate(fullpath, rotation_angle)
            else:
                log(f"[RotateRecordings] Skipping {fname} ({w}x{h})")
    log(f"[RotateRecordings] Done folder: {folder}")

def rotate_recordings():
    rotate_recordings_in_folder(folder1)
    if folder2:
        rotate_recordings_in_folder(folder2)

# ----------------------------
# Hotkey callback
# ----------------------------
def on_hotkey_pressed(pressed):
    if pressed:
        log("[RotateRecordings] Hotkey pressed. Starting rotation...")
        rotate_recordings()

# ----------------------------
# OBS Script API
# ----------------------------
def script_description():
    return "Rotate all 1920x1080 recordings in up to two folders on hotkey press."

def script_properties():
    props = obs.obs_properties_create()
    obs.obs_properties_add_int(props, "rotation_angle", "Rotation angle (degrees)", 0, 360, 90)
    obs.obs_properties_add_path(props, "folder1", "Folder 1", obs.OBS_PATH_DIRECTORY, "", None)
    obs.obs_properties_add_path(props, "folder2", "Folder 2", obs.OBS_PATH_DIRECTORY, "", None)
    return props

def script_update(settings):
    global rotation_angle, folder1, folder2
    rotation_angle = obs.obs_data_get_int(settings, "rotation_angle")
    folder1 = obs.obs_data_get_string(settings, "folder1")
    folder2 = obs.obs_data_get_string(settings, "folder2")

def script_load(settings):
    global hotkey_id
    hotkey_id = obs.obs_hotkey_register_frontend(
        "rotate_recordings.hotkey",
        "Rotate Recordings Hotkey",
        on_hotkey_pressed
    )
    hotkey_save_array = obs.obs_data_get_array(settings, "rotate_recordings.hotkey")
    obs.obs_hotkey_load(hotkey_id, hotkey_save_array)
    obs.obs_data_array_release(hotkey_save_array)
    log("[RotateRecordings] Hotkey registered.")

def script_save(settings):
    hotkey_save_array = obs.obs_hotkey_save(hotkey_id)
    obs.obs_data_set_array(settings, "rotate_recordings.hotkey", hotkey_save_array)
    obs.obs_data_array_release(hotkey_save_array)
