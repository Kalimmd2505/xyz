# utils/publish_service.py (FINALIZED WITH DRAFT PUBLISH AND DETAIL RETRIEVAL)
import json, os, random
from datetime import datetime
from typing import Optional, Tuple, Any, Dict, List

# --- CRITICAL IMPORTS FROM POST SERVICE ---
# We need to access the draft's content and delete the draft upon success.
try:
    from .post_service import get_draft_details, delete_draft
except ImportError:
    # Fallback to prevent crash during import if post_service is incomplete
    def get_draft_details(*args): return None 
    def delete_draft(*args): return True, "" 

# --- FILE CONFIGURATION ---
PUBLISH_FILE = os.path.join(os.path.dirname(__file__), "published.json")

def load_published() -> List[Dict]:
    if not os.path.exists(PUBLISH_FILE): return []
    with open(PUBLISH_FILE, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []

def save_published(data: List[Dict]):
    with open(PUBLISH_FILE, "w") as f:
        json.dump(data, f, indent=4)

# -------------------------
# Simulated publish logic
# -------------------------
def simulate_publish_to_platforms(content: str, platforms: List[str]) -> Tuple[bool, str]:
    success = random.random() > 0.2
    if success:
        return True, "Post published successfully."
    else:
        return False, "Publishing failed due to API error."

# -------------------------
# Publish Now (Standard Quick Publish)
# -------------------------
def publish_now(user_email: str, content: str, platforms: List[str]) -> Tuple[bool, str, Optional[str]]:
    success, msg = simulate_publish_to_platforms(content, platforms)
    record_id = str(datetime.now().timestamp())

    # Ensure media is logged, using a mock URL if no real upload data is passed
    media_logged = [{"url": "uploads/mock_published_img.jpg", "filename": "mock_published_img.jpg"}] if success else []

    record = {
        "id": record_id, "user": user_email, "content": content, "platforms": platforms,
        "published_at": datetime.now().isoformat(), "status": "Success" if success else "Failed",
        "message": msg, "media": media_logged 
    }

    data = load_published()
    data.append(record)
    save_published(data)

    return success, msg, record["id"]

# -------------------------
# NEW: Publish Draft (CRITICAL FEATURE - US-308)
# -------------------------
def publish_draft_now(user_email: str, draft_id: str) -> Tuple[bool, str, Optional[str]]:
    """
    Retrieves draft content, publishes it immediately, and deletes the draft.
    """
    # 1. Fetch Draft Details from post_service
    draft = get_draft_details(user_email, draft_id)
    if not draft:
        return False, f"Draft ID {draft_id} not found.", None
        
    content = draft.get('content', '')
    platforms = draft.get('platforms', [])
    
    if not content or not platforms:
        return False, "Draft content or platforms are missing.", None
        
    # 2. Attempt to Publish (uses the existing publish_now logic)
    success, msg, pub_id = publish_now(user_email, content, platforms)
    
    # 3. Clean up Draft on Success
    if success:
        delete_draft(user_email, draft_id)
        
    return success, msg, pub_id

# -------------------------
# Get Published Post Details (Required for unified content_details route)
# -------------------------
def get_published_post_details(user_email: str, post_id: str) -> Optional[Dict[str, Any]]:
    """ Fetches full details of a published post from the JSON log. """
    data = load_published()
    post = next((p for p in data if p["id"] == post_id and p["user"] == user_email), None)
    
    if post:
        return {
            "id": post["id"], 
            "type": "Published Post", 
            "content": post["content"],
            "platforms": post.get("platforms", []), 
            "status": post["status"],
            "published_at": post["published_at"],
            "media": post.get("media", [{"url": "uploads/mock_published_img.jpg", "filename": "mock_published_img.jpg"}]),
        }
    return None

# -------------------------
# Retry Failed Posts
# -------------------------
def retry_publish(post_id: str) -> Tuple[bool, str]:
    data = load_published()
    post = next((p for p in data if p["id"] == post_id), None)
    
    if not post: return False, "Post not found."

    success, msg = simulate_publish_to_platforms(post["content"], post["platforms"])
    post["status"] = "Success" if success else "Failed"
    post["message"] = msg
    post["last_retry_at"] = datetime.now().isoformat()

    save_published(data)

    return success, msg