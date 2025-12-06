from googleapiclient.discovery import build
from textblob import TextBlob
import pandas as pd
import time
import re
import os
from nltk.corpus import stopwords
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("API_KEY")
VIDEO_ID = os.getenv("VIDEO_ID")

youtube = build("youtube", "v3", developerKey=API_KEY)
stop_words = set(stopwords.words("english"))


def clean_text(text):
    text = re.sub(r"http\S+", "", text)
    text = re.sub(r"[^A-Za-z0-9 ]+", "", text)
    return text.lower().strip()


def extract_keywords(text):
    words = text.split()
    keywords = [w for w in words if w not in stop_words and len(w) > 3]
    return ", ".join(keywords[:8])


def toxicity_score(text):
    toxic_words = ["stupid", "idiot", "hate", "trash", "worst", "ugly"]
    score = sum(1 for w in toxic_words if w in text.lower())
    return min(score / 5, 1)


def is_spam(text):
    spam_words = ["subscribe", "promo", "giveaway", "click", "free", "follow"]
    return int(any(word in text.lower() for word in spam_words))


def get_sentiment(text):
    score = TextBlob(text).sentiment.polarity
    if score > 0:
        label = "Positive"
    elif score < 0:
        label = "Negative"
    else:
        label = "Neutral"
    return score, label


# -------------------------------------------
# FIXED: FETCH ALL COMMENTS USING PAGINATION
# -------------------------------------------
def get_all_comments(video_id):
    comments = []
    next_page = None

    while True:
        request = youtube.commentThreads().list(
            part="snippet",
            videoId=video_id,
            maxResults=50,
            pageToken=next_page,
            order="time"
        )

        response = request.execute()

        for item in response["items"]:
            snippet = item["snippet"]["topLevelComment"]["snippet"]

            comment_id = item["id"]
            author = snippet.get("authorDisplayName", "")
            text = snippet.get("textOriginal", "")
            published = snippet.get("publishedAt", "")
            like_count = snippet.get("likeCount", 0)

            clean = clean_text(text)
            sent_score, sent_label = get_sentiment(clean)
            spam_flag = is_spam(clean)
            tox_score = toxicity_score(clean)
            keywords = extract_keywords(clean)

            comments.append({
                "comment_id": comment_id,
                "author": author,
                "comment_text": text,
                "published_at": published,
                "like_count": like_count,
                "sentiment": sent_label,
                "sentiment_score": sent_score,
                "toxicity_score": tox_score,
                "spam_flag": spam_flag,
                "keywords": keywords
            })

        next_page = response.get("nextPageToken")

        if not next_page:
            break

    return comments


# -------------------------------------------
# REAL-TIME LOOP WITH DUPLICATE CHECK
# -------------------------------------------
while True:
    print("Fetching comments...")
    new_data = pd.DataFrame(get_all_comments(VIDEO_ID))

    file_path = "youtube_live_data.csv"
    file_exists = os.path.isfile(file_path)

    if file_exists:
        existing = pd.read_csv(file_path)

        # keep only new unique rows
        new_rows = new_data[~new_data["comment_id"].isin(existing["comment_id"])]

        if len(new_rows) > 0:
            new_rows.to_csv(file_path, mode="a", header=False, index=False)
            print(f"Added NEW rows: {len(new_rows)}")
        else:
            print("No new comments found.")
    else:
        new_data.to_csv(file_path, index=False)
        print("Created new CSV file.")

    time.sleep(30)
