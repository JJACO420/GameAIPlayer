import os
import json
from collections import Counter

def list_sessions(logs_dir):
    sessions = []
    for name in os.listdir(logs_dir):
        if name.endswith(".jsonl"):
            sessions.append(os.path.join(logs_dir, name))
    return sessions


def choose_session(logs_dir):
    sessions = list_sessions(logs_dir)
    if not sessions:
        print("[ERROR] No .jsonl session logs found in", logs_dir)
        return None

    print("Available session logs:")
    for i, path in enumerate(sessions):
        print(f"  [{i}] {os.path.basename(path)}")

    print("\nEnter the number of the session you want to analyze:")
    while True:
        choice = input("> ").strip()
        if not choice.isdigit():
            print("Please enter a number from the list.")
            continue
        idx = int(choice)
        if 0 <= idx < len(sessions):
            return sessions[idx]
        print("Invalid index, try again.")


def analyze_session(session_path):
    print(f"\n[INFO] Analyzing session: {session_path}")
    total_frames = 0
    key_counter = Counter()
    combo_counter = Counter()
    profile_name = None
    window_title = None

    with open(session_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            total_frames += 1

            if profile_name is None:
                profile_name = entry.get("profile")
            if window_title is None:
                window_title = entry.get("window_title")

            pressed = entry.get("pressed_keys", [])
            # Sort keys so combos like ["w","d"] and ["d","w"] are treated the same
            pressed_sorted = sorted(pressed)
            if pressed_sorted:
                combo = "+".join(pressed_sorted)
                combo_counter[combo] += 1
                for k in pressed_sorted:
                    key_counter[k] += 1
            else:
                combo_counter["<none>"] += 1

    print("\n=== SESSION SUMMARY ===")
    print("Session file:", os.path.basename(session_path))
    print("Profile:     ", profile_name)
    print("Window title:", window_title)
    print("Total frames:", total_frames)

    print("\n=== KEY FREQUENCIES ===")
    if key_counter:
        for key, count in key_counter.most_common():
            pct = (count / total_frames) * 100 if total_frames else 0
            print(f"  {key!r}: {count} frames ({pct:.1f}%)")
    else:
        print("  No keys were recorded as pressed in this session.")

    print("\n=== COMBO FREQUENCIES (including <none>) ===")
    for combo, count in combo_counter.most_common():
        pct = (count / total_frames) * 100 if total_frames else 0
        print(f"  {combo}: {count} frames ({pct:.1f}%)")

    print("\n[INFO] Analysis complete.\n")


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    logs_dir = os.path.join(base_dir, "logs")

    if not os.path.isdir(logs_dir):
        print("[ERROR] logs directory not found at", logs_dir)
        return

    session_path = choose_session(logs_dir)
    if not session_path:
        return

    analyze_session(session_path)


if __name__ == "__main__":
    main()
