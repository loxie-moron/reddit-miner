#!/usr/bin/env python3
"""
Reddit miner for Oonch user research.
Pulls posts and comments from e-commerce subreddits, saves as JSONL.
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import praw
from prawcore.exceptions import TooManyRequests, ResponseException

import config

# Paths
SCRIPT_DIR = Path(__file__).parent
DATA_DIR = SCRIPT_DIR / "data"
PROGRESS_FILE = SCRIPT_DIR / "progress.json"
POSTS_FILE = DATA_DIR / "all_posts.jsonl"
COMMENTS_FILE = DATA_DIR / "all_comments.jsonl"
ERROR_LOG = SCRIPT_DIR / "errors.log"

# Sort types to fetch
SORT_TYPES = ["new", "top_all", "top_year", "hot"]


def log(msg: str):
    """Print timestamped log message."""
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")


def log_error(msg: str):
    """Log error to file and print."""
    log(f"ERROR: {msg}")
    with open(ERROR_LOG, "a") as f:
        ts = datetime.now().isoformat()
        f.write(f"[{ts}] {msg}\n")


def load_progress() -> dict:
    """Load progress from checkpoint file."""
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE) as f:
            return json.load(f)
    return {"completed": {}, "post_ids": [], "comment_ids": []}


def save_progress(progress: dict):
    """Save progress to checkpoint file."""
    with open(PROGRESS_FILE, "w") as f:
        json.dump(progress, f, indent=2)


def append_jsonl(filepath: Path, record: dict):
    """Append a single record to JSONL file."""
    with open(filepath, "a") as f:
        f.write(json.dumps(record) + "\n")


def rate_limit_sleep():
    """Sleep to respect rate limits."""
    time.sleep(config.REQUEST_DELAY)


def retry_on_rate_limit(func, max_retries=3):
    """Retry function on rate limit errors."""
    for attempt in range(max_retries):
        try:
            return func()
        except TooManyRequests as e:
            wait_time = 60 * (attempt + 1)
            log(f"Rate limited. Waiting {wait_time}s before retry...")
            time.sleep(wait_time)
        except ResponseException as e:
            if "429" in str(e):
                wait_time = 60 * (attempt + 1)
                log(f"Rate limited (429). Waiting {wait_time}s before retry...")
                time.sleep(wait_time)
            else:
                raise
    raise Exception(f"Max retries ({max_retries}) exceeded")


def fetch_posts(subreddit, sort_type: str, limit: int = 1000) -> list:
    """Fetch posts from subreddit by sort type."""
    if sort_type == "new":
        return list(retry_on_rate_limit(lambda: subreddit.new(limit=limit)))
    elif sort_type == "top_all":
        return list(retry_on_rate_limit(lambda: subreddit.top(time_filter="all", limit=limit)))
    elif sort_type == "top_year":
        return list(retry_on_rate_limit(lambda: subreddit.top(time_filter="year", limit=limit)))
    elif sort_type == "hot":
        return list(retry_on_rate_limit(lambda: subreddit.hot(limit=limit)))
    else:
        raise ValueError(f"Unknown sort type: {sort_type}")


def post_to_record(post) -> dict:
    """Convert PRAW post to our schema."""
    return {
        "id": post.id,
        "type": "post",
        "subreddit": str(post.subreddit),
        "title": post.title,
        "body": post.selftext,
        "score": post.score,
        "num_comments": post.num_comments,
        "url": f"https://reddit.com{post.permalink}",
        "author": str(post.author) if post.author else "[deleted]",
        "created_utc": int(post.created_utc),
    }


def comment_to_record(comment, post) -> dict:
    """Convert PRAW comment to our schema."""
    return {
        "id": comment.id,
        "type": "comment",
        "subreddit": str(post.subreddit),
        "post_id": post.id,
        "post_title": post.title,
        "body": comment.body,
        "score": comment.score,
        "url": f"https://reddit.com{comment.permalink}",
        "author": str(comment.author) if comment.author else "[deleted]",
        "created_utc": int(comment.created_utc),
    }


def process_subreddit(reddit, subreddit_name: str, progress: dict):
    """Process a single subreddit - fetch posts and comments."""
    log(f"=== Processing r/{subreddit_name} ===")

    subreddit = reddit.subreddit(subreddit_name)

    # Track seen IDs for this run (in addition to progress file)
    seen_post_ids = set(progress.get("post_ids", []))
    seen_comment_ids = set(progress.get("comment_ids", []))

    # Initialize subreddit progress if needed
    if subreddit_name not in progress["completed"]:
        progress["completed"][subreddit_name] = []

    posts_saved = 0
    comments_saved = 0

    # Fetch posts by each sort type
    for sort_type in SORT_TYPES:
        sort_key = f"{subreddit_name}_{sort_type}"

        if sort_type in progress["completed"][subreddit_name]:
            log(f"[{subreddit_name}] Skipping {sort_type} (already done)")
            continue

        log(f"[{subreddit_name}] Fetching {sort_type} posts...")

        try:
            posts = fetch_posts(subreddit, sort_type)
            rate_limit_sleep()
        except Exception as e:
            log_error(f"Failed to fetch {sort_type} for r/{subreddit_name}: {e}")
            continue

        log(f"[{subreddit_name}] Got {len(posts)} {sort_type} posts")

        # Process each post
        for post in posts:
            # Skip if already seen
            if post.id in seen_post_ids:
                continue

            # Skip low-score posts
            if post.score < config.MIN_SCORE:
                continue

            # Save post
            record = post_to_record(post)
            append_jsonl(POSTS_FILE, record)
            seen_post_ids.add(post.id)
            posts_saved += 1

            # Fetch comments for this post
            try:
                post.comments.replace_more(limit=0)
                rate_limit_sleep()

                for comment in post.comments.list():
                    if comment.id in seen_comment_ids:
                        continue
                    if comment.score < config.MIN_SCORE:
                        continue

                    comment_record = comment_to_record(comment, post)
                    append_jsonl(COMMENTS_FILE, comment_record)
                    seen_comment_ids.add(comment.id)
                    comments_saved += 1

            except Exception as e:
                log_error(f"Failed to fetch comments for post {post.id}: {e}")
                continue

        # Mark sort type as complete
        progress["completed"][subreddit_name].append(sort_type)
        progress["post_ids"] = list(seen_post_ids)
        progress["comment_ids"] = list(seen_comment_ids)
        save_progress(progress)

        log(f"[{subreddit_name}] Completed {sort_type}. Running total: {posts_saved} posts, {comments_saved} comments")

    log(f"[{subreddit_name}] Done. Saved {posts_saved} posts, {comments_saved} comments")
    return posts_saved, comments_saved


def main():
    parser = argparse.ArgumentParser(description="Mine Reddit for e-commerce seller discussions")
    parser.add_argument("--subreddit", "-s", help="Only process this subreddit")
    parser.add_argument("--resume", "-r", action="store_true", help="Resume from checkpoint")
    args = parser.parse_args()

    # Validate credentials
    if not config.REDDIT_CLIENT_ID or not config.REDDIT_CLIENT_SECRET:
        print("ERROR: Set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET in config.py")
        print("Get credentials at: https://www.reddit.com/prefs/apps")
        sys.exit(1)

    # Ensure data directory exists
    DATA_DIR.mkdir(exist_ok=True)

    # Load progress
    progress = load_progress() if args.resume else {"completed": {}, "post_ids": [], "comment_ids": []}

    # Initialize Reddit client
    log("Connecting to Reddit API...")
    reddit = praw.Reddit(
        client_id=config.REDDIT_CLIENT_ID,
        client_secret=config.REDDIT_CLIENT_SECRET,
        user_agent=config.REDDIT_USER_AGENT,
    )

    # Determine which subreddits to process
    if args.subreddit:
        subreddits = [args.subreddit]
    else:
        subreddits = config.SUBREDDITS

    log(f"Will process: {', '.join(subreddits)}")

    # Process each subreddit
    total_posts = 0
    total_comments = 0

    for subreddit_name in subreddits:
        try:
            posts, comments = process_subreddit(reddit, subreddit_name, progress)
            total_posts += posts
            total_comments += comments
        except Exception as e:
            log_error(f"Failed to process r/{subreddit_name}: {e}")
            continue

    log("=" * 50)
    log(f"COMPLETE. Total: {total_posts} posts, {total_comments} comments")
    log(f"Data saved to: {DATA_DIR}")


if __name__ == "__main__":
    main()
