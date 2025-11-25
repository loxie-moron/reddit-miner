# Reddit API credentials
# Get these from https://www.reddit.com/prefs/apps
# 1. Click "create another app..."
# 2. Select "script" type
# 3. Fill in name (anything), redirect uri (http://localhost)
# 4. client_id is the string under your app name
# 5. client_secret is labeled "secret"

REDDIT_CLIENT_ID = ""  # paste your client_id here
REDDIT_CLIENT_SECRET = ""  # paste your secret here
REDDIT_USER_AGENT = "oonch_miner/1.0"

# Target subreddits
SUBREDDITS = [
    "Flipping",
    "poshmark",
    "EtsySellers",
    "eBay",
    "ecommerce",
    "Mercari",
    "Depop",
    "FulfillmentByAmazon",
]

# Minimum score to keep post/comment
MIN_SCORE = 5

# Rate limiting (seconds between requests)
REQUEST_DELAY = 0.6
