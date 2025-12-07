import os
import time
import json
import base64
from io import BytesIO
from datetime import datetime

import mss
from PIL import Image
import pyautogui
import pygetwindow as gw
import keyboard  # for capturing your key presses


# ---------------- PROFILE LOADING ----------------
def load_profile(profile_name: str) -> dict:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    profiles_dir = os.path.join(base_dir, "profiles")
    path = os.path.join(profiles_dir, f"{profile_name}.json")

    if not os.path.exists(path):
        print(f"[WARN] Profile '{profile_name}' not found at {path}. Using defaults.")
        return {
            "name": "default",
            "allowed_keys": ["w", "a", "s", "d"],
            "style": "explore",
        }

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    data.setdefault("allowed_keys", ["w", "a", "s", "d"])
    data.setdefault("style", "explore")
    print(f"[INFO] Loaded profile '{data.get('name', profile_name)}' from {path}")
    return data


# ---------------- WINDOW HANDLING ----------------
def find_window(title_substring: str):
    for w in gw.getAllWindows():
        if title_substring.lower() in w.title.lower():
            return w
    return None


def focus_window(window):
    try:
        window.activate()
    except Exception:
        pass

    time.sleep(0.5)
    center_x = window.left + (window.width // 2)
    center_y = window.top + (window.height // 2)
    pyautogui.click(center_x, center_y)
    time.sleep(0.3)


def capture_window_downscaled(window):
    if window.isMinimized:
        print("  [DEBUG] Window is minimized, restoring...")
        window.restore()
        time.sleep(0.5)

    left, top, right, bottom = window.left, window.top, window.right, window.bottom
    width = right - left
    height = bottom - top

    region = {"left": left, "top": top, "width": width, "height": height}
    # print(f"  [DEBUG] Capturing region {region}")

    with mss.mss() as sct:
        shot = sct.grab(region)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
        img = img.resize((320, 180))
        return img


# ---------------- TRAINING RECORDER ----------------
def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    logs_dir = os.path.join(base_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)

    # 1) Choose profile
    print("Available profiles (filenames in profiles/ without .json):")
    profiles_dir = os.path.join(base_dir, "profiles")
    if os.path.isdir(profiles_dir):
        for name in os.listdir(profiles_dir):
            if name.endswith(".json"):
                print(" -", name[:-5])
    else:
        print(" (no profiles directory found, will use default)")

    print("\nEnter profile name for training (e.g. generic_wasd):")
    profile_name = input("> ").strip() or "generic_wasd"
    profile = load_profile(profile_name)
    allowed_keys = profile.get("allowed_keys", ["w", "a", "s", "d"])

    # 2) Choose window
    print("\nAvailable windows:")
    for w in gw.getAllWindows():
        title = w.title.strip()
        if title:
            print(f"- {title}")

    print("\nEnter part of the window/game name you want to RECORD (you will play):")
    title_sub = input("> ").strip()

    window = find_window(title_sub)
    if not window:
        print(f"No window found containing: {title_sub!r}")
        return

    print(f"Attached to window: {window.title}")
    print("Focusing window...")
    focus_window(window)

    # 3) Create session log file + image folder
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_id = f"session_{profile_name}_{timestamp}"
    session_img_dir = os.path.join(logs_dir, session_id + "_frames")
    os.makedirs(session_img_dir, exist_ok=True)

    log_path = os.path.join(logs_dir, session_id + ".jsonl")

    print(f"\n[INFO] Recording session: {session_id}")
    print(f"[INFO] Log file: {log_path}")
    print(f"[INFO] Frame images in: {session_img_dir}")
    print("[INFO] Press ESC to stop recording.\n")

    frame_index = 0
    frame_interval = 0.5  # seconds between frames

    with open(log_path, "w", encoding="utf-8") as log_file:
        try:
            while True:
                if keyboard.is_pressed("esc"):
                    print("\n[INFO] ESC pressed → stopping recording.")
                    break

                start = time.time()

                # Capture frame
                img = capture_window_downscaled(window)
                frame_filename = f"frame_{frame_index:06d}.png"
                frame_path = os.path.join(session_img_dir, frame_filename)
                img.save(frame_path)

                # Capture which keys (from allowed_keys) are currently pressed
                pressed = []
                for k in allowed_keys:
                    try:
                        if keyboard.is_pressed(k):
                            pressed.append(k)
                    except:
                        # Some keys might not be readable on some systems, ignore
                        pass

                # Log entry
                entry = {
                    "session_id": session_id,
                    "frame_index": frame_index,
                    "timestamp": time.time(),
                    "frame_path": frame_path,
                    "window_title": window.title,
                    "pressed_keys": pressed,
                    "profile": profile_name,
                }
                log_file.write(json.dumps(entry) + "\n")
                log_file.flush()

                print(
                    f"[LOG] frame={frame_index}, pressed={pressed}, saved={frame_filename}"
                )

                frame_index += 1

                # Wait until next frame time
                elapsed = time.time() - start
                if elapsed < frame_interval:
                    time.sleep(frame_interval - elapsed)

        except KeyboardInterrupt:
            print("\n[INFO] KeyboardInterrupt → stopping recording.")

    print("\n[INFO] Recording finished.")
    print("[INFO] You can now use this session log for training/analysis later.")


if __name__ == "__main__":
    pyautogui.FAILSAFE = False
    main()
