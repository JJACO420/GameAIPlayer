import base64
from io import BytesIO

import mss
from PIL import Image
from openai import OpenAI

client = OpenAI()


def capture_downscaled():
    # Capture the primary monitor and downscale it
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        shot = sct.grab(monitor)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
        img = img.resize((640, 360))  # downscale to save tokens
        return img


def img_to_b64(img: Image.Image) -> str:
    buf = BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def main():
    print("Capturing screen and sending to ChatGPT...")
    img = capture_downscaled()
    img_b64 = img_to_b64(img)

    response = client.chat.completions.create(
        model="gpt-4.1-mini",  # vision-capable model
        messages=[
            {
                "role": "system",
                "content": "You look at PC screenshots and describe what is on the screen in one short sentence.",
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "What is on this screen?"},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{img_b64}"
                        },
                    },
                ],
            },
        ],
    )

    print("Model says:", response.choices[0].message.content)


if __name__ == "__main__":
    main()
