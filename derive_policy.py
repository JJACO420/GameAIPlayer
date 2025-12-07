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

    print("\nEnter the number of the session you want to derive a policy from:")
    while True:
        choice = input("> ").strip()
        if not choice.isdigit():
            print("Please enter a number from the list.")
            continue
        idx = int(choice)
        if 0 <= idx < len(sessions):
            return sessions[idx]
        print("Invalid index, try again.")


def derive_key_weights(session_path):
    key_counter = Counter()
    total_frames = 0
    profile_name = None

    with open(session_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            total_frames += 1

            if profile_name is None:
                profile_name = entry.get("profile", "unknown")

            pressed = entry.get("pressed_keys", [])
            for k in pressed:
                key_counter[k] += 1

    if total_frames == 0:
        print("[ERROR] No frames in session.")
        return profile_name, {}

    if not key_counter:
        print("[WARN] No keys were recorded as pressed in this session.")
        return profile_name, {}

    # Convert counts to normalized weights
    total_presses = sum(key_counter.values())
    key_weights = {}
    for key, count in key_counter.items():
        key_weights[key] = count / total_presses

    return profile_name, key_weights


def load_base_profile(base_dir, profile_name):
    profiles_dir = os.path.join(base_dir, "profiles")
    path = os.path.join(profiles_dir, f"{profile_name}.json")
    if not os.path.exists(path):
        print(f"[WARN] Base profile '{profile_name}' not found. Creating a generic one.")
        return {
            "name": profile_name,
            "description": "Auto-derived generic profile.",
            "allowed_keys": ["w", "a", "s", "d"],
            "style": "explore",
            "decision_interval": 2.5,
            "default_duration_ms": 700,
            "min_duration_ms": 300,
            "max_duration_ms": 1200
        }

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    return data


def save_learned_profile(base_dir, base_profile_name, key_weights):
    profiles_dir = os.path.join(base_dir, "profiles")
    os.makedirs(profiles_dir, exist_ok=True)

    learned_name = base_profile_name + "_learned"
    path = os.path.join(profiles_dir, f"{learned_name}.json")

    base_profile = load_base_profile(base_dir, base_profile_name)

    # Merge key_weights into profile
    base_profile["name"] = learned_name
    base_profile["key_weights"] = key_weights

    with open(path, "w", encoding="utf-8") as f:
        json.dump(base_profile, f, indent=2)

    print(f"[INFO] Saved learned profile to {path}")
    return learned_name


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    logs_dir = os.path.join(base_dir, "logs")

    if not os.path.isdir(logs_dir):
        print("[ERROR] logs directory not found at", logs_dir)
        return

    session_path = choose_session(logs_dir)
    if not session_path:
        return

    print(f"\n[INFO] Using session: {session_path}")
    profile_name_from_session, key_weights = derive_key_weights(session_path)

    if not key_weights:
        print("[INFO] No key weights derived (no presses). Nothing to do.")
        return

    print("\nDerived key weights (raw):")
    for k, w in key_weights.items():
        print(f"  {k}: {w:.3f}")

    # Ask which base profile to use
    print("\nEnter base profile name to extend (press Enter for session profile or 'generic_wasd'):")
    default_base = profile_name_from_session or "generic_wasd"
    base_profile_name = input(f"[default: {default_base}] > ").strip() or default_base

    learned_name = save_learned_profile(base_dir, base_profile_name, key_weights)

    print("\n[INFO] Learned profile ready:", learned_name)
    print("You can now select this profile in loop_test.py.")


if __name__ == "__main__":
    main()
