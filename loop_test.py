import time
import json
import base64
import os
from io import BytesIO
from collections import deque

import mss
from PIL import Image
import pyautogui
import pygetwindow as gw
from openai import OpenAI

client = OpenAI()


# -------------------------------------------------------------
# PROFILE LOADING
# -------------------------------------------------------------
def load_profile(profile_name: str) -> dict:
    """
    Load a JSON game profile from profiles/<name>.json.
    Falls back to sane defaults if missing.
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    profiles_dir = os.path.join(base_dir, "profiles")
    path = os.path.join(profiles_dir, f"{profile_name}.json")

    if not os.path.exists(path):
        print(f"[WARN] Profile '{profile_name}' not found at {path}. Using defaults.")
        return {
            "name": "default",
            "allowed_keys": ["w", "a", "s", "d"],
            "style": "fast_cautious_explore",
            "decision_interval": 0.7,
            "default_duration_ms": 120,
            "min_duration_ms": 50,
            "max_duration_ms": 220,
        }

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Ensure required fields with sensible defaults
    data.setdefault("allowed_keys", ["w", "a", "s", "d"])
    data.setdefault("style", "fast_cautious_explore")
    data.setdefault("decision_interval", 0.7)
    data.setdefault("default_duration_ms", 120)
    data.setdefault("min_duration_ms", 50)
    data.setdefault("max_duration_ms", 220)

    print(f"[INFO] Loaded profile '{data.get('name', profile_name)}' from {path}")
    return data


# -------------------------------------------------------------
# WINDOW HANDLING
# -------------------------------------------------------------
def find_window(title_substring: str):
    """Return the first window whose title contains the substring."""
    for w in gw.getAllWindows():
        if title_substring.lower() in w.title.lower():
            return w
    return None


def focus_window(window):
    """Bring the window to the foreground and click inside it."""
    try:
        window.activate()
    except Exception:
        # Some windows don't support activate()
        pass

    time.sleep(0.5)

    # Click center to ensure keyboard focus
    center_x = window.left + (window.width // 2)
    center_y = window.top + (window.height // 2)
    pyautogui.click(center_x, center_y)
    time.sleep(0.3)


def capture_window_downscaled(window):
    """Capture the given window region and downscale it."""
    if window.isMinimized:
        print("  [DEBUG] Window is minimized, restoring...")
        window.restore()
        time.sleep(0.5)

    left, top, right, bottom = window.left, window.top, window.right, window.bottom
    width = right - left
    height = bottom - top

    region = {"left": left, "top": top, "width": width, "height": height}
    print(f"  [DEBUG] Capturing region {region}")

    with mss.mss() as sct:
        shot = sct.grab(region)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
        # Smaller image = fewer tokens = faster + cheaper
        img = img.resize((160, 90))
        return img


# -------------------------------------------------------------
# ENCODING IMAGE FOR AI
# -------------------------------------------------------------
def img_to_b64(img: Image.Image) -> str:
    buf = BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


# -------------------------------------------------------------
# SHORT-TERM MEMORY TEXT
# -------------------------------------------------------------
def build_history_text(history_deque):
    """
    Turn recent actions into a short text summary for the model.
    Example entries:
    {"step": 12, "action": "press_key", "key": "k", "duration_ms": 100}
    """
    if not history_deque:
        return "No past actions yet."

    lines = []
    for h in history_deque:
        if h["action"] == "press_key":
            lines.append(
                f"step {h['step']}: pressed '{h['key']}' for {h['duration_ms']} ms"
            )
        elif h["action"] == "key_sequence":
            seq = ",".join(h.get("keys", []))
            lines.append(
                f"step {h['step']}: key_sequence [{seq}] with per_key_ms={h.get('per_key_ms', 80)}"
            )
        else:
            lines.append(
                f"step {h['step']}: idle for {h['duration_ms']} ms"
            )
    return "\n".join(lines)


# -------------------------------------------------------------
# CHATGPT DECISION-MAKING (LOGICAL, STATEFUL)
# -------------------------------------------------------------
def call_agent(img_b64: str, profile: dict, history_deque, step: int) -> dict:
    """
    Ask the model what action to take and return JSON.
    Supports:
      - press_key
      - key_sequence
      - idle

    The model receives:
      - current game screen
      - recent action history
      - goals & style
      - allowed keys and key_weights
    """
    allowed_keys = profile.get("allowed_keys", ["w", "a", "s", "d"])
    style = profile.get("style", "fast_cautious_explore")
    key_weights = profile.get("key_weights", {})

    allowed_keys_str = ", ".join(f'"{k}"' for k in allowed_keys)

    if key_weights:
        weights_desc = ", ".join(
            f"{k}:{key_weights.get(k, 0):.2f}" for k in allowed_keys
        )
        weight_prompt = (
            "Historically in this game, keys have been used with these relative frequencies: "
            f"{weights_desc}. You may use this as a soft prior, "
            "but ONLY press a key if it clearly makes sense given the current screen state.\n"
        )
    else:
        weight_prompt = ""

    history_text = build_history_text(history_deque)

    system_prompt = (
        "You are controlling a character in a game using ONLY the keyboard.\n"
        f"Play style: {style}.\n"
        "Primary goals:\n"
        "  - Survive and avoid unnecessary damage.\n"
        "  - Avoid obvious danger (monsters, traps, fire, explosions, vehicles, etc.).\n"
        "  - Explore new areas rather than walking in circles.\n"
        "  - Loot useful items when it is reasonably safe.\n"
        "  - Open, close, and move through doors/windows logically.\n"
        "  - Manage inventory when needed (eat/drink when appropriate, reload, wear gear), "
        "but DO NOT spam inventory keys without a clear on-screen reason.\n"
        + weight_prompt +
        "You must look carefully at the CURRENT game screen when deciding what to do.\n"
        "If you are not reasonably confident about a useful key to press, prefer 'idle'.\n"
        "You MUST reply with ONLY a single JSON object, and nothing else.\n"
        "Schema:\n"
        "{\n"
        '  "action": "press_key" | "key_sequence" | "idle",\n'
        '  "key": string (required if action == "press_key"),\n'
        '  "keys": [string, ...] (required if action == "key_sequence"),\n'
        '  "duration_ms": integer,\n'
        '  "per_key_ms": integer (optional, used if action == "key_sequence")\n'
        "}\n"
        "Constraints:\n"
        f"  - Any key in 'key' or 'keys' MUST be one of: [{allowed_keys_str}].\n"
        "  - Only use 'key_sequence' for short, meaningful combos (e.g. open a menu and confirm a choice).\n"
        "  - DO NOT output random or repeated keys with no clear purpose.\n"
        "  - It is ALWAYS acceptable to choose 'idle' when nothing useful is obvious.\n"
    )

    user_text = (
        f"Current logical step: {step}.\n"
        "Here is a short memory of recent actions you (the agent) took:\n"
        f"{history_text}\n\n"
        "Now you see the current game screen. Choose the single most reasonable next action.\n"
        "If you are stuck or unsure, choose an 'idle' action with a modest duration.\n"
    )

    print("  [DEBUG] Sending frame + history to model...")
    try:
        response = client.chat.completions.create(
            model="gpt-4.1-mini",
            timeout=8,
            messages=[
                {
                    "role": "system",
                    "content": system_prompt,
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": user_text,
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{img_b64}"
                            },
                        },
                    ],
                },
            ],
            temperature=0.3,
        )
    except Exception as e:
        print(f"  [ERROR] Model request failed: {repr(e)}")
        return {
            "action": "idle",
            "duration_ms": profile.get("default_duration_ms", 120),
        }

    print("  [DEBUG] Got response from model.")
    text = response.choices[0].message.content.strip()
    print("Raw model output:", text)

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        print("JSON parse error → defaulting to idle.")
        data = {"action": "idle", "duration_ms": profile.get("default_duration_ms", 120)}

    # Normalize and validate
    act_type = data.get("action", "idle")

    # Clamp duration
    default_ms = int(profile.get("default_duration_ms", 120))
    min_ms = int(profile.get("min_duration_ms", 50))
    max_ms = int(profile.get("max_duration_ms", 220))
    raw_dur_ms = int(data.get("duration_ms", default_ms))
    dur_ms = max(min_ms, min(raw_dur_ms, max_ms))
    data["duration_ms"] = dur_ms

    if act_type == "press_key":
        key = data.get("key", None)
        if key is None or key not in allowed_keys:
            print("  [WARN] Invalid/missing key for press_key; falling back to idle.")
            data = {"action": "idle", "duration_ms": dur_ms}

    elif act_type == "key_sequence":
        keys = data.get("keys", [])
        if not isinstance(keys, list) or not keys:
            print("  [WARN] Invalid or empty key_sequence; falling back to idle.")
            data = {"action": "idle", "duration_ms": dur_ms}
        else:
            # Filter to allowed keys
            filtered = [k for k in keys if k in allowed_keys]
            if not filtered:
                print(
                    "  [WARN] key_sequence contained no allowed keys; falling back to idle."
                )
                data = {"action": "idle", "duration_ms": dur_ms}
            else:
                data["keys"] = filtered
                per_key_default = max(40, min(120, dur_ms // max(1, len(filtered))))
                per_key_ms = int(data.get("per_key_ms", per_key_default))
                per_key_ms = max(30, min(200, per_key_ms))
                data["per_key_ms"] = per_key_ms

    else:
        data["action"] = "idle"

    return data


# -------------------------------------------------------------
# INPUT EXECUTION
# -------------------------------------------------------------
def execute_action(action: dict, profile: dict):
    """Press keys, run sequences, or idle based on action."""
    act_type = action.get("action", "idle")
    dur_ms = int(action.get("duration_ms", profile.get("default_duration_ms", 120)))
    dur = dur_ms / 1000.0

    if act_type == "press_key":
        key = action.get("key", profile.get("allowed_keys", ["w"])[0])
        print(f"[ACTION] press_key '{key}' for {dur:.2f}s (requested {dur_ms} ms)")
        pyautogui.keyDown(key)
        time.sleep(dur)
        pyautogui.keyUp(key)

    elif act_type == "key_sequence":
        keys = action.get("keys", [])
        per_key_ms = int(action.get("per_key_ms", 80))
        per_key = per_key_ms / 1000.0
        print(
            f"[ACTION] key_sequence {keys} with per_key_ms={per_key_ms}, total ~{len(keys)*per_key_ms} ms"
        )
        for k in keys:
            pyautogui.keyDown(k)
            time.sleep(per_key)
            pyautogui.keyUp(k)
            time.sleep(0.02)

    else:
        print(f"[ACTION] idle for {dur:.2f}s (requested {dur_ms} ms)")
        time.sleep(dur)


# -------------------------------------------------------------
# MAIN LOOP (EVERY ACTION IS A FRESH DECISION)
# -------------------------------------------------------------
def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    profiles_dir = os.path.join(base_dir, "profiles")

    # Choose profile
    print("Available profiles (filenames in profiles/ without .json):")
    if os.path.isdir(profiles_dir):
        for name in os.listdir(profiles_dir):
            if name.endswith(".json"):
                print(" -", name[:-5])
    else:
        print(" (no profiles directory found, will use default)")

    print("\nEnter profile name (e.g. cdda_default, cdda_default_learned, realtime_wasd):")
    profile_name = input("> ").strip() or "generic_wasd"
    profile = load_profile(profile_name)

    print("\nAvailable windows:")
    for w in gw.getAllWindows():
        title = w.title.strip()
        if title:
            print(f"- {title}")

    print("\nEnter part of the window/game name you want the AI to control:")
    title_sub = input("> ").strip()

    window = find_window(title_sub)
    if not window:
        print(f"No window found containing: {title_sub!r}")
        return

    print(f"Attached to window: {window.title}")
    print("Focusing window...")
    focus_window(window)

    print("Logical AI control loop starting. Ctrl+C to stop.")

    step = 0
    history_deque = deque(maxlen=12)

    while True:
        try:
            step += 1
            print(f"\n=== LOGIC STEP {step} ===")

            # 1) Capture frame
            img = capture_window_downscaled(window)
            img_b64 = img_to_b64(img)

            # 2) Decide a fresh action based on screen + history
            action = call_agent(img_b64, profile, history_deque, step)

            # 3) Execute that action
            execute_action(action, profile)

            # 4) Record into history
            hist_entry = {
                "step": step,
                "action": action.get("action", "idle"),
                "duration_ms": int(
                    action.get("duration_ms", profile.get("default_duration_ms", 120))
                ),
            }
            if action.get("action") == "press_key":
                hist_entry["key"] = action.get("key")
            elif action.get("action") == "key_sequence":
                hist_entry["keys"] = action.get("keys", [])
                hist_entry["per_key_ms"] = int(action.get("per_key_ms", 80))

            history_deque.append(hist_entry)

        except KeyboardInterrupt:
            print("\nKeyboardInterrupt → stopping loop.")
            break
        except Exception as e:
            print(f"\n[ERROR] Exception in main loop: {repr(e)}")
            time.sleep(1)


if __name__ == "__main__":
    pyautogui.FAILSAFE = False
    main()
