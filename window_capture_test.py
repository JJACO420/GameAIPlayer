import time

import mss
from PIL import Image
import pygetwindow as gw


def list_windows():
    print("Open windows:")
    for w in gw.getAllWindows():
        title = w.title.strip()
        if title:
            print(f"- {title}")


def capture_window(title_substring: str):
    # Find the first window whose title contains the substring
    target = None
    for w in gw.getAllWindows():
        if title_substring.lower() in w.title.lower():
            target = w
            break

    if target is None:
        raise RuntimeError(f"No window found containing: {title_substring!r}")

    # Ensure it's not minimized
    if target.isMinimized:
        print("Window is minimized, restoring it...")
        target.restore()
        time.sleep(0.5)

    left, top, right, bottom = target.left, target.top, target.right, target.bottom
    width = right - left
    height = bottom - top

    print(f"Capturing window: {target.title} ({left}, {top}, {width}, {height})")

    region = {"left": left, "top": top, "width": width, "height": height}

    with mss.mss() as sct:
        shot = sct.grab(region)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
        return img


def main():
    list_windows()
    print("\nType part of the window title you want to capture (e.g. 'Notepad' or game name):")
    title_sub = input("> ").strip()

    img = capture_window(title_sub)
    img.save("window_capture.png")
    print("Saved window_capture.png")


if __name__ == "__main__":
    main()
