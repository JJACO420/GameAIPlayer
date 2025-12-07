import time
from io import BytesIO

import mss
from PIL import Image

def capture_fullscreen():
    with mss.mss() as sct:
        monitor = sct.monitors[1]  # primary monitor
        shot = sct.grab(monitor)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
        return img

def main():
    print("Capturing screen every 2 seconds. Ctrl+C to stop.")
    i = 0
    while True:
        img = capture_fullscreen()
        filename = f"screenshot_{i}.png"
        img.save(filename)
        print(f"Saved {filename}")
        i += 1
        time.sleep(2)

if __name__ == "__main__":
    main()
