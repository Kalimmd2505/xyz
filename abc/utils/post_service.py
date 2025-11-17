# utils/post_service.py (FINAL FULL VERSION – ALL FEATURES WORKING)

import os
import json
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional
from uuid import uuid4
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


# ================================================================
# FILE LOCATIONS
# ================================================================
BASE_DIR = os.path.dirname(__file__)
DRAFTS_FILE = os.path.join(BASE_DIR, "drafts.json")
SCHEDULE_FILE = os.path.join(BASE_DIR, "scheduled.json")

# STATIC UPLOAD DIRECTORY
PROJECT_ROOT = os.path.dirname(BASE_DIR)
STATIC_UPLOADS_DIR = os.path.join(PROJECT_ROOT, "static", "uploads")
os.makedirs(STATIC_UPLOADS_DIR, exist_ok=True)


# ================================================================
# INTERNAL HELPERS — DRAFT STORAGE
# ================================================================
def _ensure_drafts_file():
    os.makedirs(BASE_DIR, exist_ok=True)
    if not os.path.exists(DRAFTS_FILE):
        with open(DRAFTS_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)


def _load_drafts() -> Dict[str, List[Dict[str, Any]]]:
    _ensure_drafts_file()
    try:
        with open(DRAFTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except:
        return {}


def _save_drafts(data: Dict[str, List[Dict[str, Any]]]):
    _ensure_drafts_file()
    with open(DRAFTS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ================================================================
# MEDIA HANDLER — SAVE UPLOADED FILES
# ================================================================
def _save_uploaded_files(files: List[FileStorage]) -> List[Dict[str, Any]]:
    saved = []
    for f in files or []:
        if not isinstance(f, FileStorage) or not f.filename:
            continue

        original = secure_filename(f.filename)

        unique_name = f"{int(datetime.now().timestamp())}_{original}"
        save_path = os.path.join(STATIC_UPLOADS_DIR, unique_name)

        # collision check
        if os.path.exists(save_path):
            unique_name = f"{uuid4().hex}_{original}"
            save_path = os.path.join(STATIC_UPLOADS_DIR, unique_name)

        try:
            f.save(save_path)
            saved.append({
                "id": uuid4().hex,
                "original_filename": original,
                "filename": unique_name,
                "url": f"uploads/{unique_name}"
            })
        except:
            continue
    return saved


# ================================================================
# DRAFTS — CREATE, LIST, DELETE, DETAILS, UPDATE
# ================================================================
def create_draft(user_email: str, title: str, content: str,
                 platforms: List[str], files: List[FileStorage]) -> Tuple[bool, str]:

    if not user_email:
        return False, "Not authenticated."

    if not title or not content:
        return False, "Title and content are required."

    media_meta = _save_uploaded_files(files)
    if not media_meta:
        media_meta = [{
            "id": "mock",
            "filename": "mock_draft_img.jpg",
            "url": "uploads/mock_draft_img.jpg"
        }]

    drafts = _load_drafts()
    user_drafts = drafts.get(user_email, [])

    draft = {
        "id": f"draft_{int(datetime.utcnow().timestamp())}",
        "title": title.strip(),
        "content": content.strip(),
        "platforms": platforms,
        "created_at": datetime.utcnow().isoformat() + "Z",
        "media": media_meta
    }

    user_drafts.append(draft)
    drafts[user_email] = user_drafts
    _save_drafts(drafts)

    return True, "Draft saved successfully."


def list_drafts(user_email: str) -> List[Dict[str, Any]]:
    return _load_drafts().get(user_email, [])


def delete_draft(user_email: str, draft_id: str) -> Tuple[bool, str]:
    drafts = _load_drafts()
    user_drafts = drafts.get(user_email, [])

    new_list = [d for d in user_drafts if d["id"] != draft_id]

    if len(new_list) != len(user_drafts):
        drafts[user_email] = new_list
        _save_drafts(drafts)
        return True, "Draft deleted."

    return False, "Draft not found."


def get_draft_details(user_email: str, draft_id: str) -> Optional[Dict[str, Any]]:
    user_drafts = _load_drafts().get(user_email, [])
    for d in user_drafts:
        if d["id"] == draft_id:
            return {
                "id": d["id"],
                "type": "Draft",
                "title": d.get("title"),
                "content": d.get("content"),
                "platforms": d.get("platforms", []),
                "media": d.get("media", []),
                "created_at": d.get("created_at")
            }
    return None


def update_draft(user_email: str, draft_id: str, title: str, content: str,
                 platforms: List[str], files: List[FileStorage], remove_media_ids: List[str]):

    drafts = _load_drafts()
    user_drafts = drafts.get(user_email, [])

    for idx, d in enumerate(user_drafts):
        if d["id"] == draft_id:

            if title:
                d["title"] = title.strip()
            if content:
                d["content"] = content.strip()

            d["platforms"] = platforms or []

            if remove_media_ids:
                d["media"] = [m for m in d.get("media", []) if m["id"] not in remove_media_ids]

            new_media = _save_uploaded_files(files)
            if new_media:
                d.setdefault("media", [])
                d["media"].extend(new_media)

            d["updated_at"] = datetime.utcnow().isoformat()
            user_drafts[idx] = d
            drafts[user_email] = user_drafts
            _save_drafts(drafts)
            return True, "Draft updated successfully."

    return False, "Draft not found."


# ================================================================
# SCHEDULED POSTS — LOAD/SAVE HELPERS
# ================================================================
def _ensure_schedule_file():
    os.makedirs(BASE_DIR, exist_ok=True)
    if not os.path.exists(SCHEDULE_FILE):
        with open(SCHEDULE_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f)


def _load_scheduled():
    _ensure_schedule_file()
    try:
        with open(SCHEDULE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except:
        return {}


def _save_scheduled(data):
    _ensure_schedule_file()
    with open(SCHEDULE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _parse_scheduled_at(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except:
            return None
    return None


# ================================================================
# CREATE SCHEDULED POST
# ================================================================
def create_scheduled_post(user_email: str, content: str, platforms: List[str],
                          scheduled_at: str, files: List[FileStorage]):

    if not user_email:
        return False, "Not authenticated."

    if not content and all(f.filename == "" for f in files):
        return False, "Content or media required."

    dt = _parse_scheduled_at(scheduled_at)
    if not dt:
        return False, "Invalid datetime."

    if dt <= datetime.now():
        return False, "Scheduled time must be in the future."

    scheduled = _load_scheduled()
    user_list = scheduled.get(user_email, [])

    media = _save_uploaded_files(files)

    post = {
        "id": f"sch_{int(datetime.utcnow().timestamp())}_{uuid4().hex[:6]}",
        "content": content.strip(),
        "account_ids": platforms,
        "account_names": platforms,
        "scheduled_at": dt.isoformat(),
        "status": "Scheduled",
        "failed_reason": None,
        "media": media,
        "media_preview": media[0]["url"] if media else None,
        "created_at": datetime.utcnow().isoformat()
    }

    user_list.append(post)
    scheduled[user_email] = user_list
    _save_scheduled(scheduled)

    return True, "Post scheduled successfully."


# ================================================================
# LIST SCHEDULED POSTS
# ================================================================
def list_scheduled_posts(user_email: str):
    scheduled = _load_scheduled()
    posts = scheduled.get(user_email, [])

    out = []
    for p in posts:
        try:
            sat = datetime.fromisoformat(p["scheduled_at"])
            scheduled_local = sat.strftime("%Y-%m-%d %H:%M")
        except:
            scheduled_local = p["scheduled_at"]

        summary = p["content"][:140] + ("..." if len(p["content"]) > 140 else "")

        out.append({
            "id": p["id"],
            "summary": summary,
            "account_names": p.get("account_names", []),
            "scheduled_at_local": scheduled_local,
            "status": p.get("status", "Scheduled"),
            "failed_reason": p.get("failed_reason"),
            "media_preview": (p["media"][0]["url"] if p.get("media") else None)
        })

    return out


# ================================================================
# FETCH SINGLE SCHEDULED POST (EDIT PAGE)
# ================================================================
def get_scheduled_post(user_email: str, post_id: str):
    scheduled = _load_scheduled()
    posts = scheduled.get(user_email, [])

    for p in posts:
        if p["id"] == post_id:
            try:
                sat = datetime.fromisoformat(p["scheduled_at"])
                dt_str = sat.strftime("%Y-%m-%dT%H:%M")
            except:
                dt_str = p["scheduled_at"]

            return {
                "id": p["id"],
                "content": p["content"],
                "account_ids": p["account_ids"],
                "scheduled_at_iso": dt_str,
                "media": p.get("media", [])
            }

    return None


# ================================================================
# UPDATE SCHEDULED POST
# ================================================================
def update_scheduled_post(user_email, post_id, content, platforms,
                          scheduled_at, files, remove_media):

    scheduled = _load_scheduled()
    posts = scheduled.get(user_email, [])

    for idx, p in enumerate(posts):
        if p["id"] == post_id:

            dt = _parse_scheduled_at(scheduled_at)
            if not dt:
                return False, "Invalid datetime."

            if dt <= datetime.now():
                return False, "Scheduled time must be future."

            p["content"] = content.strip()
            p["account_ids"] = platforms
            p["account_names"] = platforms

            if remove_media:
                p["media"] = [m for m in p.get("media", []) if m["id"] not in remove_media]
                p["media_preview"] = p["media"][0]["url"] if p.get("media") else None

            new_files = _save_uploaded_files(files)
            if new_files:
                p.setdefault("media", [])
                p["media"].extend(new_files)
                p["media_preview"] = p["media"][0]["url"]

            p["scheduled_at"] = dt.isoformat()
            p["status"] = "Scheduled"
            p["updated_at"] = datetime.utcnow().isoformat()

            posts[idx] = p
            scheduled[user_email] = posts
            _save_scheduled(scheduled)

            return True, "Scheduled post updated."

    return False, "Scheduled post not found."


# ================================================================
# DELETE SCHEDULED POST
# ================================================================
def delete_scheduled_post(user_email, post_id):

    scheduled = _load_scheduled()
    posts = scheduled.get(user_email, [])

    for idx, p in enumerate(posts):
        if p["id"] == post_id:

            for m in p.get("media", []):
                try:
                    path = os.path.join(STATIC_UPLOADS_DIR, m.get("filename"))
                    if os.path.exists(path):
                        os.remove(path)
                except:
                    pass

            posts.pop(idx)
            scheduled[user_email] = posts
            _save_scheduled(scheduled)

            return True, "Scheduled post deleted."

    return False, "Not found."


# ================================================================
# GET SCHEDULED POST DETAILS (CONTENT DETAILS PAGE)
# ================================================================
def get_scheduled_post_details(user_email, post_id):
    scheduled = _load_scheduled()
    posts = scheduled.get(user_email, [])

    for p in posts:
        if p["id"] == post_id:
            return {
                "id": p["id"],
                "type": "Scheduled Post",
                "content": p["content"],
                "accounts": p.get("account_names", []),
                "scheduled_at": p["scheduled_at"],
                "status": p["status"],
                "media": p.get("media", []),
                "created_at": p["created_at"]
            }

    return None
