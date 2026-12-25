import os
import json
import requests
from bs4 import BeautifulSoup

CHANNELS = ["VahidOnline", "IranintlTV"]
STATE_FILE = "state.json"

BOT_TOKEN = os.environ["BALE_BOT_TOKEN"]
CHAT_ID = "1978248228"


def load_state():
    if not os.path.exists(STATE_FILE):
        return {}

    with open(STATE_FILE, "r") as f:
        data = json.load(f)

    # سازگاری با سابقه نسخه قبلی برنامه
    if "last_id" in data:
        return {"VahidOnline": data["last_id"]}

    return data


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


def get_posts(channel):
    url = f"https://t.me/s/{channel}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    posts = []

    for item in soup.select(".tgme_widget_message"):
        post_id = item.get("data-post", "").split("/")[-1]

        if not post_id.isdigit():
            continue

        text_box = item.select_one(".tgme_widget_message_text")
        post_text = (
            text_box.get_text("\n", strip=True)
            if text_box else ""
        )

        posts.append({
            "id": int(post_id),
            "text": post_text,
            "link": f"https://t.me/{channel}/{post_id}",
            "channel": channel
        })

    return sorted(posts, key=lambda p: p["id"])


def send_to_bale(message):
    url = f"https://tapi.bale.ai/bot{BOT_TOKEN}/sendMessage"

    response = requests.post(
        url,
        json={"chat_id": CHAT_ID, "text": message},
        timeout=30
    )
    response.raise_for_status()

    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(f"Bale API error: {result}")


def main():
    state = load_state()

    for channel in CHANNELS:
        print(f"Checking {channel}...")

        posts = get_posts(channel)

        if not posts:
            print(f"No posts found for {channel}")
            continue

        # کانال جدید: فقط از آخرین پست به بعد رصد شود
        if channel not in state:
            state[channel] = posts[-1]["id"]
            save_state(state)
            print(f"Initialized {channel}")
            continue

        new_posts = [
            p for p in posts
            if p["id"] > state[channel]
        ]

        for post in new_posts:
            message = (
                f"📢 پست جدید از {channel}\n\n"
                + (post["text"] or "پست جدید (بدون متن)")
                + "\n\n🔗 لینک پست:\n"
                + post["link"]
            )

            if len(message) > 4000:
                message = message[:3900] + "\n\nمتن کوتاه شده است.\n" + post["link"]

            send_to_bale(message)

            state[channel] = post["id"]
            save_state(state)

            print(f"Sent {channel}/{post['id']}")

        print(f"{channel}: {len(new_posts)} new posts")


if __name__ == "__main__":
    main()
