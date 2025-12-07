import os
import subprocess
import sys


def run_script(script_name):
    """
    Run another Python script in this same environment.
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))
    script_path = os.path.join(base_dir, script_name)

    if not os.path.exists(script_path):
        print(f"[ERROR] Script not found: {script_path}")
        return

    # Use the same Python interpreter that's running this launcher
    python_exe = sys.executable

    print(f"\n[INFO] Running: {python_exe} {script_path}\n")
    try:
        subprocess.run([python_exe, script_path], check=False)
    except Exception as e:
        print(f"[ERROR] Failed to run script: {repr(e)}")


def main_menu():
    while True:
        print("\n============================")
        print("  GameAIPlayer Launcher")
        print("============================")
        print("1) AI Plays Game (loop_test.py)")
        print("2) Training Mode - You Play, It Records (training_recorder.py)")
        print("3) Analyze a Session Log (analyze_session.py)")
        print("4) Derive Learned Profile from Session (derive_policy.py)")
        print("5) Exit")
        print("============================")
        choice = input("Select an option (1-5): ").strip()

        if choice == "1":
            run_script("loop_test.py")
        elif choice == "2":
            run_script("training_recorder.py")
        elif choice == "3":
            run_script("analyze_session.py")
        elif choice == "4":
            run_script("derive_policy.py")
        elif choice == "5":
            print("Goodbye.")
            break
        else:
            print("Invalid choice, try again.")


if __name__ == "__main__":
    main_menu()
