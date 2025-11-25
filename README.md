# Reddit Miner

Scrapes Reddit for e-commerce seller discussions. Saves raw data as JSONL for later LLM processing.

## Setup

1. Clone and install dependencies:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2. Get Reddit API credentials:
   - Go to https://www.reddit.com/prefs/apps
   - Click "create another app..."
   - Select "script" type
   - Fill in name (anything), redirect uri (`http://localhost`)
   - Note your client_id (under app name) and client_secret

3. Create config:
```bash
cp config.example.py config.py
# Edit config.py with your credentials
```

## Usage

```bash
# Run on specific subreddit
python miner.py --subreddit Flipping

# Run on all configured subreddits
python miner.py

# Resume interrupted scrape
python miner.py --resume
```

## Output

Data saved to `data/` directory:
- `all_posts.jsonl` - Post records
- `all_comments.jsonl` - Comment records

## Rate Limits

Uses Reddit free tier (100 req/min). Script includes 0.6s delay between requests.
