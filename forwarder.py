
import os
import json
import re
import html
import time
import requests

from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


# -----------------------------
# Configuration
# -----------------------------

CHANNELS = {
    "VahidOnline": "وحید آنلاین",
    "IranintlTV": "ایران اینترنشنال",
}

STATE_FILE = "state.json"

BOT_TOKEN = os.environ["BALE_BOT_TOKEN"]
CHAT_ID = "1978248228"

BASE_URL = f"https://tapi.bale.ai/bot{BOT_TOKEN}/"


# -----------------------------
# HTTP Session
# -----------------------------

session = requests.Session()

session.headers.update({
    "User-Agent": "Mozilla/5.0"
})

retry = Retry(
    total=3,
    connect=3,
    read=2,
    backoff_factor=2,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET"],
    respect_retry_after_header=True
)

adapter = HTTPAdapter(max_retries=retry)

session.mount("https://", adapter)
session.mount("http://", adapter)


# -----------------------------
# State Management
# -----------------------------

def load_state():

    if not os.path.exists(STATE_FILE):
        return {
            "channels": {},
            "progress": {}
        }

    with open(STATE_FILE, "r", encoding="utf-8") as f:
        old = json.load(f)

    # New format
    if "channels" in old:
        old.setdefault("progress", {})
        return old

    # Migrate old state format
    channels = {}

    if "last_id" in old:
        channels["VahidOnline"] = old["last_id"]
    else:
        for key, value in old.items():
            if isinstance(value, int):
                channels[key] = value

    return {
        "channels": channels,
        "progress": {}
    }


def save_state(state):

    temp_file = STATE_FILE + ".tmp"

    with open(temp_file, "w", encoding="utf-8") as f:
        json.dump(
            state,
            f,
            ensure_ascii=False,
            indent=2
        )

    os.replace(temp_file, STATE_FILE)


# -----------------------------
# Bale API
# -----------------------------

def bale_request(method, data):

    url = BASE_URL + method

    response = session.post(
        url,
        json=data,
        timeout=60
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Bale API error: {result}"
        )

    return result


# -----------------------------
# Telegram Channel Reader
# -----------------------------

def get_posts(channel):

    url = f"https://t.me/s/{channel}"

    response = session.get(
        url,
        timeout=40
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    posts = []

    for item in soup.select(
        ".tgme_widget_message"
    ):

        post_id = item.get(
            "data-post", ""
        ).split("/")[-1]

        if not post_id.isdigit():
            continue

        text_box = item.select_one(
            ".tgme_widget_message_text"
        )

        text = (
            text_box.get_text(
                "\n",
                strip=True
            )
            if text_box else ""
        )

        photos = []

        for element in item.select(
            ".tgme_widget_message_photo_wrap"
        ):

            style = element.get(
                "style", ""
            )

            match = re.search(
                r"background-image:\s*url\(['\"]?(.*?)['\"]?\)",
                style
            )

            if match:

                media_url = html.unescape(
                    match.group(1)
                )

                if media_url.startswith("https://"):
                    photos.append(media_url)

        posts.append({
            "id": int(post_id),
            "text": text,
            "link": (
                f"https://t.me/{channel}/{post_id}"
            ),
            "photos": list(dict.fromkeys(photos))
        })

    return sorted(
        posts,
        key=lambda p: p["id"]
    )


# -----------------------------
# Video Extraction
# -----------------------------

def get_video_url(post_link):

    try:

        response = session.get(
            post_link + "?embed=1&mode=tme",
            timeout=40
        )

        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        video = soup.select_one(
            "video[src]"
        )

        if video:
            return video.get("src"), True

        source = soup.select_one(
            "video source[src]"
        )

        if source:
            return source.get("src"), True

        # Page loaded successfully, no video found
        return None, True

    except Exception as error:

        print(
            f"Video extraction error: {error}"
        )

        # Retry extraction in next execution
        return None, False


# -----------------------------
# Message Preparation
# -----------------------------

def prepare_message(channel, post):

    title = CHANNELS[channel]

    message = (
        f"📢 پست جدید از {title}\n\n"
        + (post["text"] or "پست جدید")
        + f"\n\n🔗 لینک پست:\n{post['link']}"
    )

    if len(message) > 4000:

        message = (
            message[:3850]
            + "\n\n"
            + post["link"]
        )

    return message


# -----------------------------
# Send One Post
# -----------------------------

def send_post(channel, post, state):

    title = CHANNELS[channel]

    progress_key = f"{channel}:{post['id']}"

    progress = state["progress"].setdefault(
        progress_key,
        {
            "text_sent": False,
            "photos_sent": [],
            "video_checked": False,
            "video_sent": False
        }
    )

    # 1. Send text

    if not progress["text_sent"]:

        message = prepare_message(
            channel,
            post
        )

        bale_request(
            "sendMessage",
            {
                "chat_id": CHAT_ID,
                "text": message
            }
        )

        progress["text_sent"] = True

        save_state(state)

        print(
            f"Text sent: {progress_key}"
        )

    # 2. Send photos

    for index, photo_url in enumerate(
        post["photos"]
    ):

        if photo_url in progress["photos_sent"]:
            continue

        caption = (
            f"📷 عکس {index + 1} از {title}"
        )

        bale_request(
            "sendPhoto",
            {
                "chat_id": CHAT_ID,
                "photo": photo_url,
                "caption": caption
            }
        )

        progress["photos_sent"].append(
            photo_url
        )

        save_state(state)

        print(
            f"Photo sent: {progress_key}"
        )

    # 3. Extract and send video

    if not progress["video_checked"]:

        video_url, checked = get_video_url(
            post["link"]
        )

        if not checked:
            raise RuntimeError(
                f"Video extraction incomplete: {progress_key}"
            )

        if video_url:

            bale_request(
                "sendVideo",
                {
                    "chat_id": CHAT_ID,
                    "video": video_url,
                    "caption": (
                        f"🎬 ویدئو از {title}"
                    )
                }
            )

            progress["video_sent"] = True

            print(
                f"Video sent: {progress_key}"
            )

        progress["video_checked"] = True

        save_state(state)

    return True


# -----------------------------
# Main
# -----------------------------

def main():

    state = load_state()

    for channel in CHANNELS:

        print(
            f"\nChecking channel: {channel}"
        )

        try:

            posts = get_posts(channel)

        except Exception as error:

            print(
                f"Channel fetch failed: {error}"
            )

            continue

        if not posts:

            print(
                f"No posts found: {channel}"
            )

            continue

        # First execution: initialize without
        # forwarding historical posts

        if channel not in state["channels"]:

            state["channels"][channel] = (
                posts[-1]["id"]
            )

            save_state(state)

            print(
                f"Initialized: {channel}"
            )

            continue

        last_id = state["channels"][channel]

        new_posts = [
            p for p in posts
            if p["id"] > last_id
        ]

        print(
            f"Found {len(new_posts)} new posts"
        )

        for post in new_posts:

            try:

                send_post(
                    channel,
                    post,
                    state
                )

                # Update last ID only after
                # all sending stages succeed

                state["channels"][channel] = (
                    post["id"]
                )

                progress_key = (
                    f"{channel}:{post['id']}"
                )

                state["progress"].pop(
                    progress_key,
                    None
                )

                save_state(state)

                print(
                    f"Completed: {channel}/{post['id']}"
                )

            except Exception as error:

                print(
                    f"POST FAILED: {channel}/{post['id']}"
                )

                print(
                    f"Error: {error}"
                )

                # Stop this channel.
                # Retry this post next time.

                break

        time.sleep(2)


if __name__ == "__main__":

    main()
