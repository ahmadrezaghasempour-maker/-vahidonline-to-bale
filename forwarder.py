import os
import json
import requests
from bs4 import BeautifulSoup

CHANNEL = "VahidOnline"
STATE_FILE = "state.json"

BOT_TOKEN = os.environ["BALE_BOT_TOKEN"]
CHAT_ID = "1978248228"

def load_state():
    if not os.path.exists(STATE_FILE):
        return None
    with open(STATE_FILE, "r") as f:
        return json.load(f).get("last_id", 0)

def save_state(last_id):
    with open(STATE_FILE, "w") as f:
        json.dump({"last_id": last_id}, f)

def get_posts():
    url = f"https://t.me/s/{CHANNEL}"
    response = requests.get(url, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    posts = []

    for item in soup.select(".tgme_widget_message"):
        post_id = item.get("data-post", "").split("/")[-1]

        if not post_id.isdigit():
            continue

        text_box = item.select_one(".tgme_widget_message_text")
        text = text_box.get_text("\n", strip=True) if text_box else ""

        posts.append({
            "id": int(post_id),
            "text": text,
            "link": f"https://t.me/{CHANNEL}/{post_id}"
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
    posts = get_posts()

    if not posts:
        print("No posts found.")
        return

    last_id = load_state()

    # اولین اجرا: پست‌های قبلی ارسال نمی‌شوند.
    if last_id is None:
        save_state(posts[-1]["id"])
        print("Initial setup completed.")
        return

    new_posts = [p for p in posts if p["id"] > last_id]

    for post in new_posts:
        message = (
            "📢 پست جدید از وحید آنلاین\n\n"
            + (post["text"] or "پست جدید (بدون متن)")
            + "\n\n🔗 لینک پست:\n"
            + post["link"]
        )

        if len(message) > 4000:
            message = message[:3950] + "\n\nمتن کوتاه شده است.\n" + post["link"]

        send_to_bale(message)
        save_state(post["id"])
        print(f"Sent post {post['id']}")

    print(f"Finished. New posts: {len(new_posts)}")

if __name__ == "__main__":
    main()
