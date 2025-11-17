from flask import Flask, render_template, request, redirect, url_for, session, flash, send_file, make_response
import re
from functools import wraps
from datetime import datetime as _dt, timedelta
from uuid import uuid4
import traceback
from markupsafe import Markup
import time
import csv
from io import StringIO, BytesIO
import os
import logging

# basic logging to console for debugging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
# ---------------- PDF generation (robust) ----------------
try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import letter
    reportlab_installed = True
except Exception:
    canvas = None
    letter = None
    reportlab_installed = False

# ---------------- SOCIAL / AUTH / CONTENT SERVICES ----------------
from utils.social_service import (
    connect_social_account,
    disconnect_social_account,
    get_connected_accounts,
    link_multi_accounts,
    simulate_oauth_flow,
    check_platform_permissions,
)

# Auth/User management (api_mock)
from utils import api_mock

register_user = api_mock.register_user
login_user = api_mock.login_user
reset_password = api_mock.reset_password
logout_user = api_mock.logout_user
update_profile = api_mock.update_profile
update_user_role = api_mock.update_user_role
get_all_users = api_mock.get_all_users

# Content & posts
# Import the post_service module and safely pick functions (so missing names won't cause ImportError)
import utils.post_service as post_service

# Required functions — provide safe fallbacks if missing
create_draft = getattr(post_service, "create_draft", lambda *a, **k: (False, "create_draft not implemented"))
list_drafts = getattr(post_service, "list_drafts", lambda *a, **k: [])
create_scheduled_post = getattr(post_service, "create_scheduled_post", lambda *a, **k: (False, "create_scheduled_post not implemented"))
list_scheduled_posts = getattr(post_service, "list_scheduled_posts", lambda *a, **k: [])
get_scheduled_post = getattr(post_service, "get_scheduled_post", lambda *a, **k: None)
delete_scheduled_post = getattr(post_service, "delete_scheduled_post", lambda *a, **k: (False, "delete_scheduled_post not implemented"))
get_draft_details = getattr(post_service, "get_draft_details", lambda *a, **k: None)
get_scheduled_post_details = getattr(post_service, "get_scheduled_post_details", lambda *a, **k: None)
delete_draft = getattr(post_service, "delete_draft", lambda *a, **k: (False, "delete_draft not implemented"))
update_scheduled_post = getattr(post_service, "update_scheduled_post", lambda *a, **k: (False, "update_scheduled_post not implemented"))
update_draft = getattr(post_service, "update_draft", lambda *a, **k: (False, "update_draft not implemented"))

from utils.publish_service import (
    publish_now, retry_publish, load_published,
    publish_draft_now, get_published_post_details
)

# ---------------- VALIDATORS (fallback) ----------------
try:
    from utils.validators import is_valid_email, is_strong_password
except Exception:
    def is_valid_email(email):
        pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
        return bool(re.match(pattern, email))

    def is_strong_password(password):
        return isinstance(password, str) and len(password) >= 6

VALID_ROLES = ["Admin", "Creator", "Analyst", "Client"]

# ---------------- JINJA Filters ----------------
def jinja_format_number(value):
    try:
        return f"{int(value):,}"
    except Exception:
        return value

def jinja_datetime_format(value):
    if not value:
        return "N/A"
    try:
        dt_obj = _dt.fromisoformat(value.replace('Z', '+00:00'))
        return dt_obj.strftime("%b %d, %Y at %I:%M %p UTC")
    except Exception:
        return value

# ---------------- APP CONFIG ----------------
app = Flask(__name__)
app.secret_key = os.environ.get("SMMS_SECRET_KEY", "super_secret_dev_key")
app.jinja_env.filters["format_number"] = jinja_format_number
app.jinja_env.filters["datetime_format"] = jinja_datetime_format

# ---------------- MOCK ANALYTICS DATA & HELPERS ----------------
MOCK_PLATFORMS = [
    {"platform_id": 1, "platform_name": "Facebook"},
    {"platform_id": 2, "platform_name": "Twitter"},
    {"platform_id": 3, "platform_name": "Instagram"},
]

MOCK_POST_ANALYTICS = [
    {"post_identifier": "fb_post_1", "post_date": "2025-10-25", "platform_name": "Facebook", "likes_count": 550, "comments_count": 45, "content_summary": "First mock post summary."},
    {"post_identifier": "tw_post_1", "post_date": "2025-10-20", "platform_name": "Twitter", "likes_count": 120, "comments_count": 10, "content_summary": "Second mock post summary."},
    {"post_identifier": "fb_post_2", "post_date": "2025-11-10", "platform_name": "Facebook", "likes_count": 800, "comments_count": 90, "content_summary": "Third mock post summary."},
    {"post_identifier": "ig_post_1", "post_date": "2025-11-05", "platform_name": "Instagram", "likes_count": 1200, "comments_count": 75, "content_summary": "Fourth mock post summary."},
]

def get_detailed_post_analysis(post_id):
    post = next((p for p in MOCK_POST_ANALYTICS if p["post_identifier"] == post_id), None)
    if not post:
        return None

    total_eng = post.get("likes_count", 0) + post.get("comments_count", 0)
    reach = post.get("reach", 15000)
    try:
        eng_rate = round((total_eng / reach) * 100, 2) if reach and reach > 0 else 0.0
    except Exception:
        eng_rate = 0.0

    media_url = url_for('static', filename='uploads/mock_img.jpg')
    return {
        "post_identifier": post_id,
        "platform": post["platform_name"],
        "summary": post["content_summary"],
        "date": post["post_date"],
        "metrics": {
            "likes": post["likes_count"],
            "comments": post["comments_count"],
            "shares": 50,
            "reach": reach,
            "engagement_rate": eng_rate
        },
        "media_url": media_url
    }

def get_all_platforms():
    return MOCK_PLATFORMS

def get_overall_engagement(start_date=None, end_date=None, platform_id=None):
    data = MOCK_POST_ANALYTICS
    if platform_id:
        target_platform = next((p for p in MOCK_PLATFORMS if p["platform_id"] == platform_id), None)
        if target_platform:
            data = [p for p in data if p["platform_name"] == target_platform["platform_name"]]

    return {
        'total_likes': sum(p.get('likes_count', 0) for p in data),
        'total_comments': sum(p.get('comments_count', 0) for p in data),
        'total_posts': len(data)
    }

def get_post_wise_analytics(start_date=None, end_date=None, platform_id=None):
    if platform_id:
        target_platform = next((p for p in MOCK_PLATFORMS if p["platform_id"] == platform_id), None)
        if target_platform:
            return [p for p in MOCK_POST_ANALYTICS if p["platform_name"] == target_platform["platform_name"]]
    return MOCK_POST_ANALYTICS

def get_trending_posts(limit=5):
    data = sorted(
        MOCK_POST_ANALYTICS,
        key=lambda x: x.get("likes_count", 0) + x.get("comments_count", 0),
        reverse=True
    )
    return data[:limit]

# ---------------- Retry wrapper ----------------
def call_with_retry(fn, *args, max_retries=3, delay=1, **kwargs):
    last_exc = None
    for i in range(max_retries):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            last_exc = e
            logger.warning("Call failed (%d/%d): %s", i + 1, max_retries, e)
            if i < max_retries - 1:
                time.sleep(delay)
    logger.error("All retries failed: %s", last_exc)
    raise last_exc

# ---------------- Auth decorators ----------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_email' not in session:
            flash('Please log in to access this page.', 'error')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(role="Admin"):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            if session.get('user_role') != role:
                flash("403 Forbidden: You do not have permission to access this page.", 'error')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# ---------------- AUTH ROUTES ----------------
@app.route('/')
def index():
    if session.get('user_email'):
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    # if already logged in
    if session.get('user_email'):
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if not is_valid_email(email):
            flash("Please enter a valid email address.", 'error')
        elif not password:
            flash("Please enter your password.", 'error')
        else:
            try:
                success, message, role, name = login_user(email, password)
            except Exception as e:
                logger.exception("login_user failed: %s", e)
                success, message, role, name = False, "Login service error.", None, None

            if success:
                # canonical session key used across app: user_email
                session['logged_in'] = True
                session['user_email'] = email
                session['user_role'] = role
                session['user_name'] = name
                flash(f"Welcome back, {name} (Role: {role})!", 'success')
                return redirect(url_for('dashboard'))
            else:
                flash(message or "Login failed.", 'error')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    email = session.get('user_email')
    try:
        success, message = logout_user(email)
    except Exception:
        success, message = True, "Logged out."

    session.clear()
    flash(message if success else "Logout had issues; session cleared.", 'success' if success else 'error')
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip().lower()
        role_choice = request.form.get('role_choice')
        initial_role = "Admin" if role_choice == "Admin" else "Creator"
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not name:
            flash("Name cannot be empty.", 'error')
        elif not is_valid_email(email):
            flash("Please enter a valid email address.", 'error')
        elif not is_strong_password(password):
            flash("Password must be at least 6 characters long.", 'error')
        elif password != confirm_password:
            flash("Passwords do not match.", 'error')
        else:
            success, message = register_user(email, password, name, initial_role)
            if success:
                flash(message + f" You registered as **{initial_role}** and can now log in.", 'success')
                return redirect(url_for('login'))
            else:
                flash(message, 'error')

    return render_template('register.html')

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        new_password = request.form.get('new_password', '')

        if not is_valid_email(email):
            flash("Please enter a valid email address.", 'error')
        elif not is_strong_password(new_password):
            flash("New password must be at least 6 characters long.", 'error')
        elif new_password.strip() == "":
            flash("New password cannot be empty.", 'error')
        else:
            success, message = reset_password(email, new_password)
            if success:
                flash(message + " Please log in with your new password.", 'success')
                return redirect(url_for('login'))
            else:
                flash(message, 'error')

    return render_template('forgot_password.html')

# ---------------- DASHBOARD ----------------
@app.route('/dashboard')
@login_required
def dashboard():
    try:
        draft_list = list_drafts(session['user_email']) or []
    except Exception:
        logger.exception("list_drafts failed")
        draft_list = []
    try:
        scheduled_list = list_scheduled_posts(session['user_email']) or []
    except Exception:
        logger.exception("list_scheduled_posts failed")
        scheduled_list = []

    draft_count = len(draft_list)
    scheduled_count = len(scheduled_list)

    trending = get_trending_posts()
    return render_template(
        'dashboard.html',
        user_name=session.get('user_name'),
        user_role=session.get('user_role'),
        is_admin=(session.get('user_role') == 'Admin'),
        draft_count=draft_count,
        scheduled_count=scheduled_count,
        trending=trending
    )

# ---------------- PROFILE & ROLE MANAGEMENT ----------------
@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        new_name = request.form.get('new_name', '').strip()

        if not new_name:
            flash("Name cannot be empty.", 'error')
        else:
            success, message = update_profile(session['user_email'], new_name)
            if success:
                session['user_name'] = new_name
                flash(message, 'success')
                return redirect(url_for('profile'))
            else:
                flash(message, 'error')

    return render_template(
        'profile.html',
        user_email=session.get('user_email'),
        user_name=session.get('user_name'),
        user_role=session.get('user_role')
    )

@app.route('/role_management', methods=['GET', 'POST'])
@role_required("Admin")
def role_management():
    user_list = get_all_users()
    editable_users = [u for u in user_list if u['email'] != session.get('user_email')]

    selected_email = request.form.get('selected_email')
    current_role_for_selection = None
    if selected_email:
        selected_user = next((u for u in user_list if u['email'] == selected_email), None)
        if selected_user:
            current_role_for_selection = selected_user['role']

    if request.method == 'POST' and request.form.get('action') == 'update_role':
        user_email_to_update = request.form.get('user_email_to_update')
        new_role = request.form.get('new_role')

        if user_email_to_update and new_role in VALID_ROLES:
            success, message = update_user_role(
                admin_email=session['user_email'],
                user_email=user_email_to_update,
                new_role=new_role
            )
            if success:
                flash(message, 'success')
                return redirect(url_for('role_management'))
            else:
                flash(message, 'error')
        else:
            flash("Invalid user or role selection.", 'error')

    return render_template(
        'role_management.html',
        user_list=user_list,
        editable_users=editable_users,
        valid_roles=VALID_ROLES,
        current_email=session.get('user_email'),
        selected_email=selected_email,
        current_role_for_selection=current_role_for_selection
    )

# ---------------- SOCIAL ACCOUNT ROUTES ----------------
@app.route('/connect_account', methods=['GET', 'POST'])
@login_required
def connect_account():
    platforms = ["Facebook", "Twitter", "Instagram", "LinkedIn"]
    if request.method == 'POST':
        platform = request.form.get('platform')
        account_id = request.form.get('account_id', '').strip()
        display_name = request.form.get('display_name', '').strip()

        allowed, perm_msg = check_platform_permissions(session.get('user_role'), platform)
        if not allowed:
            flash(perm_msg, 'error')
            return redirect(url_for('connect_account'))

        ok, code, oauth_msg = simulate_oauth_flow(platform, account_id)
        if not ok:
            flash(oauth_msg, 'error')
            return redirect(url_for('connect_account'))

        try:
            ok2, msg = call_with_retry(connect_social_account, session['user_email'], platform, account_id, display_name, max_retries=3, delay=1)
        except Exception as e:
            ok2, msg = False, f"Failed to connect account after retries: {e}"

        if ok2:
            flash(msg, 'success')
            return redirect(url_for('view_connected_accounts'))
        else:
            flash(msg, 'error')

    return render_template('connect_account.html', platforms=platforms)

@app.route('/view_accounts')
@login_required
def view_connected_accounts():
    try:
        accounts = call_with_retry(get_connected_accounts, session['user_email'], max_retries=3, delay=1) or []
    except Exception:
        logger.exception("get_connected_accounts failed")
        accounts = []
    return render_template('view_connected_accounts.html', accounts=accounts)

@app.route('/disconnect_account/<account_id>', methods=['POST'])
@login_required
def disconnect_account_route(account_id):
    try:
        ok, msg = call_with_retry(disconnect_social_account, session['user_email'], account_id, max_retries=3, delay=1)
    except Exception as e:
        ok, msg = False, f"Failed to disconnect after retries: {e}"

    flash(msg, 'success' if ok else 'error')
    return redirect(url_for('view_connected_accounts'))

@app.route('/multi_link', methods=['GET', 'POST'])
@login_required
def multi_account_linking():
    platforms = ["Facebook", "Twitter", "Instagram", "LinkedIn"]

    if request.method == "POST":
        platform = request.form.get("platform")
        bulk = request.form.get("bulk", "")
        ids = [i.strip() for i in bulk.split(",") if i.strip()]

        allowed, perm_msg = check_platform_permissions(session.get('user_role'), platform)
        if not allowed:
            flash(perm_msg, "error")
            return redirect(url_for('multi_account_linking'))

        if not ids:
            flash("Provide at least one account id.", "error")
            return redirect(url_for('multi_account_linking'))

        connected = []
        skipped = []
        for aid in ids:
            ok_oauth, code, oauth_msg = simulate_oauth_flow(platform, aid)
            if not ok_oauth:
                skipped.append({"id": aid, "reason": oauth_msg})
                continue
            try:
                ok2, result = call_with_retry(link_multi_accounts, session['user_email'], platform, [{"account_id": aid, "display_name": ""}], max_retries=3, delay=1)
            except Exception as e:
                ok2, result = False, {"error": str(e)}

            if ok2:
                connected.extend(result.get("connected", []))
            else:
                if isinstance(result, dict) and result.get("skipped"):
                    skipped.extend(result.get("skipped"))
                else:
                    error_msg = result.get("error", "failed to link") if isinstance(result, dict) else str(result)
                    skipped.append({"id": aid, "reason": error_msg})

        if connected:
            flash("Connected: " + ", ".join(connected), "success")
        if skipped:
            skipped_display = [f"{s.get('id') or 'N/A'} ({s.get('reason', 'Unknown')})" for s in skipped]
            flash("Skipped: " + ", ".join(skipped_display), "warning")

        return redirect(url_for('multi_account_linking'))

    return render_template('multi_account_linking.html', platforms=platforms)

# ---------------- DRAFTS ----------------
@app.route('/drafts/new')
@login_required
def drafts_new():
    return redirect(url_for('content_select'))

@app.route('/drafts')
@login_required
def drafts_list():
    drafts = list_drafts(session['user_email'])
    return render_template('drafts.html', drafts=drafts)

# ---------------- SCHEDULING / SCHEDULED POSTS ----------------
@app.route('/scheduled/new', methods=['GET'])
@login_required
def schedule_post():
    try:
        connected_accounts = call_with_retry(get_connected_accounts, session['user_email'], max_retries=3, delay=1)
    except Exception:
        logger.exception("get_connected_accounts failed in schedule_post")
        connected_accounts = []

    draft_id = request.args.get('draft_id')
    draft = None
    if draft_id:
        try:
            draft = get_draft_details(session['user_email'], draft_id)
        except Exception:
            draft = None

    default_dt = _dt.now() + timedelta(hours=1)
    default_schedule_iso = default_dt.isoformat(timespec='minutes')

    return render_template(
        'schedule_post.html',
        connected_accounts=connected_accounts,
        draft=draft,
        default_schedule_iso=default_schedule_iso
    )

@app.route('/scheduled', methods=['POST'])
@login_required
def scheduled_create_post():
    content = request.form.get('content', '').strip()
    platforms = request.form.getlist('platforms')
    scheduled_at = request.form.get('scheduled_at', '').strip()
    files = request.files.getlist('media')

    if not content and (not files or all(getattr(f, "filename", "") == '' for f in files)):
        flash('Post must include content or a media file.', 'error')
        return redirect(url_for('schedule_post'))

    try:
        # Accept ISO-like input or convertible string
        scheduled_dt = _dt.fromisoformat(scheduled_at)
        if scheduled_dt <= _dt.now():
            flash('Please select a future date and time.', 'error')
            return redirect(url_for('schedule_post'))
    except Exception:
        flash('Invalid date/time format.', 'error')
        return redirect(url_for('schedule_post'))

    try:
        ok, msg = create_scheduled_post(session['user_email'], content, platforms, scheduled_dt, files)
    except Exception as e:
        logger.exception("create_scheduled_post failed")
        ok, msg = False, str(e)

    if ok:
        flash(msg, 'success')
        return redirect(url_for('scheduled_posts_list'))
    else:
        flash(msg or 'Failed to schedule post', 'error')
        return redirect(url_for('schedule_post'))

@app.route('/scheduled', methods=['GET'])
@login_required
def scheduled_posts_list():
    try:
        posts = list_scheduled_posts(session['user_email'])
    except Exception as e:
        logger.exception("list_scheduled_posts failed")
        posts = []
    # helpful debug: log number of posts found for current user
    logger.info("User %s has %d scheduled posts", session.get('user_email'), len(posts))
    return render_template('scheduled_posts_list.html', posts=posts)

@app.route('/scheduled/<post_id>/edit', methods=['GET'])
@login_required
def edit_scheduled_post(post_id):
    post = get_scheduled_post(session['user_email'], post_id)
    if not post:
        flash('Scheduled post not found.', 'error')
        return redirect(url_for('scheduled_posts_list'))

    try:
        connected_accounts = call_with_retry(get_connected_accounts, session['user_email'], max_retries=3, delay=1)
    except Exception:
        connected_accounts = []

    return render_template('edit_scheduled_post.html', post=post, connected_accounts=connected_accounts)

@app.route('/scheduled/<post_id>/edit', methods=['POST'])
@login_required
def update_scheduled_post_route(post_id):
    content = request.form.get('content', '').strip()
    platforms = request.form.getlist('platforms')
    scheduled_at = request.form.get('scheduled_at', '').strip()
    remove_media = request.form.getlist('remove_media')
    files = request.files.getlist('media')

    try:
        scheduled_dt = _dt.fromisoformat(scheduled_at)
        if scheduled_dt <= _dt.now():
            flash('Please select a future date and time.', 'error')
            return redirect(url_for('edit_scheduled_post', post_id=post_id))
    except Exception:
        flash('Invalid date/time format.', 'error')
        return redirect(url_for('edit_scheduled_post', post_id=post_id))

    try:
        ok, msg = update_scheduled_post(session['user_email'], post_id, content, platforms, scheduled_dt, files, remove_media)
    except Exception as e:
        logger.exception("update_scheduled_post failed")
        ok, msg = False, str(e)

    if ok:
        flash(msg, 'success')
        return redirect(url_for('scheduled_posts_list'))
    else:
        flash(msg or 'Failed to update scheduled post', 'error')
        return redirect(url_for('edit_scheduled_post', post_id=post_id))

@app.route('/api/scheduled/<post_id>', methods=['DELETE'])
@login_required
def api_delete_scheduled_post(post_id):
    try:
        ok, msg = delete_scheduled_post(session['user_email'], post_id)
    except Exception as e:
        logger.exception("delete_scheduled_post failed")
        ok, msg = False, str(e)

    if ok:
        return ('', 204)
    else:
        return ({"error": msg or "Failed to delete scheduled post"}, 400)

# ---------------- PUBLISH / FAILED / PUBLISHED ----------------
@app.route('/publish_now', methods=['GET', 'POST'])
@login_required
def publish_now_route():
    try:
        accounts = call_with_retry(get_connected_accounts, session['user_email'], max_retries=3, delay=1) or []
    except Exception:
        accounts = []

    if request.method == 'POST':
        content = request.form.get('content', '').strip()
        platforms = request.form.getlist('platforms')

        if not content:
            flash("Post content cannot be empty.", "error")
            return redirect(url_for('publish_now_route'))

        try:
            success, msg, pub_id = publish_now(session['user_email'], content, platforms)
        except Exception as e:
            logger.exception("publish_now failed")
            success, msg, pub_id = False, str(e), None

        flash(msg, 'success' if success else 'error')
        return redirect(url_for('dashboard'))

    return render_template('publish_now.html', accounts=accounts)

@app.route('/failed_posts')
@login_required
def failed_posts():
    data = load_published()
    failed = [p for p in data if p.get("status") == "Failed"]
    return render_template('failed_posts.html', posts=failed)

@app.route('/retry/<post_id>', methods=['POST'])
@login_required
def retry_failed_post(post_id):
    success, msg = retry_publish(post_id)
    flash(msg, 'success' if success else 'error')
    return redirect(url_for('failed_posts'))

@app.route('/published_posts')
@login_required
def published_posts():
    data = load_published()
    return render_template('published_posts.html', posts=data)

# ---------------- ANALYTICS ----------------
@app.route('/analytics', methods=['GET'])
@login_required
def analytics_dashboard():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')

    platform_id_str = request.args.get('platform_id')
    platform_id = None
    if platform_id_str:
        try:
            platform_id = int(platform_id_str)
        except ValueError:
            flash("Invalid platform ID provided.", 'error')

    platforms_list = get_all_platforms()
    overall_metrics = get_overall_engagement(start_date=start_date, end_date=end_date, platform_id=platform_id)
    post_analytics = get_post_wise_analytics(start_date=start_date, end_date=end_date, platform_id=platform_id)

    return render_template(
        'analytics_dashboard.html',
        overall_metrics=overall_metrics,
        post_analytics=post_analytics,
        platforms_list=platforms_list,
        selected_start_date=start_date,
        selected_end_date=end_date,
        selected_platform_id=platform_id
    )

@app.route('/analytics/post/<post_id>')
@login_required
def analytics_post_details(post_id):
    details = get_detailed_post_analysis(post_id)
    if not details:
        flash("Analytics data not found for this post.", 'error')
        return redirect(url_for('analytics_dashboard'))
    return render_template('analytics_post_details.html', post=details)

@app.route('/analytics/export/csv')
@login_required
def export_analytics_csv():
    data = get_post_wise_analytics()
    si = StringIO()
    writer = csv.writer(si)
    writer.writerow(["Post ID", "Platform", "Likes", "Comments", "Date"])
    for p in data:
        writer.writerow([
            p.get('post_identifier'),
            p.get('platform_name'),
            p.get('likes_count', 0),
            p.get('comments_count', 0),
            p.get('post_date', '')
        ])
    resp = make_response(si.getvalue())
    resp.headers["Content-Disposition"] = "attachment; filename=analytics.csv"
    resp.headers["Content-type"] = "text/csv"
    return resp

@app.route('/analytics/export/pdf')
@login_required
def export_analytics_pdf():
    if not reportlab_installed or canvas is None or letter is None:
        flash("PDF export requires the 'reportlab' library. Run: pip install reportlab", 'error')
        return redirect(url_for('analytics_dashboard'))

    data = get_post_wise_analytics()
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    c.setFont("Helvetica", 12)
    y = 750
    c.drawString(50, 770, "Analytics Report (PDF Export)")
    for p in data:
        line = f"{p.get('post_identifier')} | {p.get('platform_name')} | Likes={p.get('likes_count',0)} | Comments={p.get('comments_count',0)}"
        c.drawString(50, y, line)
        y -= 18
        if y < 50:
            c.showPage()
            c.setFont("Helvetica", 12)
            y = 750
    c.save()
    buffer.seek(0)
    return send_file(buffer, as_attachment=True, download_name="analytics.pdf", mimetype='application/pdf')

# ---------------- TRENDING POSTS PAGE ----------------
@app.route('/trending')
@login_required
def trending_posts_page():
    """
    Show top trending posts and their engagement rate.
    Uses get_trending_posts() and calculates engagement_rate = (likes + comments) / reach * 100.
    """
    try:
        posts = get_trending_posts()  # uses your mock analytics or real function
    except Exception:
        posts = []

    trending_list = []
    for p in posts:
        likes = int(p.get("likes_count", 0) or 0)
        comments = int(p.get("comments_count", 0) or 0)
        # keep compatibility: if the post already has 'reach', use it; otherwise use a mock default
        reach = int(p.get("reach", 15000) or 15000)

        total_eng = likes + comments
        try:
            engagement_rate = round((total_eng / reach) * 100, 2) if reach and reach > 0 else 0.0
        except Exception:
            engagement_rate = 0.0

        trending_list.append({
            "post_identifier": p.get("post_identifier"),
            "platform": p.get("platform_name"),
            "likes": likes,
            "comments": comments,
            "reach": reach,
            "engagement_rate": engagement_rate
        })

    return render_template('trending.html', posts=trending_list)

# ---------------- CONTENT FLOW ----------------
@app.route('/content/select', methods=['GET'])
@login_required
def content_select():
    platforms_to_create = ["Instagram", "Facebook", "Twitter", "LinkedIn"]
    try:
        connected_accounts = call_with_retry(get_connected_accounts, session['user_email'], max_retries=3, delay=1)
    except Exception:
        logger.exception("get_connected_accounts failed in content_select")
        connected_accounts = []

    connected_platforms = list(set(acc['platform'] for acc in connected_accounts)) if connected_accounts else []
    return render_template('content_select.html', platforms=platforms_to_create, connected_platforms=connected_platforms)

@app.route('/content/editor/<platform_name>', methods=['GET', 'POST'])
@login_required
def content_editor(platform_name):
    platform_name = platform_name.lower()
    template_name = f"editors/{platform_name}_editor.html"
    try:
        connected_accounts = call_with_retry(get_connected_accounts, session['user_email'], max_retries=3, delay=1)
    except Exception:
        connected_accounts = []

    platform_accounts = [acc for acc in connected_accounts if acc['platform'].lower() == platform_name] if connected_accounts else []

    if request.method == 'POST':
        content = request.form.get('content', '')
        selected_accounts = request.form.getlist('platforms')
        files = request.files.getlist('media')
        ok, msg = create_draft(session['user_email'], f"Draft for {platform_name} - {content[:20]}", content, selected_accounts, files=files)
        flash(msg, 'success' if ok else 'error')
        if ok:
            return redirect(url_for('drafts_list'))

    return render_template(template_name, platform=platform_name.capitalize(), accounts=platform_accounts)

@app.route('/content/details/<content_type>/<item_id>')
@login_required
def content_details(content_type, item_id):
    details = None
    if content_type == 'draft':
        details = get_draft_details(session['user_email'], item_id)
    elif content_type == 'scheduled':
        details = get_scheduled_post_details(session['user_email'], item_id)
    elif content_type == 'published':
        details = get_published_post_details(session['user_email'], item_id)

    if not details:
        flash("Content item not found or unauthorized access.", 'error')
        return redirect(url_for('dashboard'))

    return render_template('content_details.html', details=details, content_type=content_type.capitalize())

@app.route('/publish/draft/<draft_id>', methods=['POST'])
@login_required
def publish_draft(draft_id):
    try:
        success, message, post_id = publish_draft_now(session['user_email'], draft_id)
    except Exception as e:
        logger.exception("publish_draft failed")
        success, message, post_id = False, str(e), None
    flash(message, 'success' if success else 'error')
    return redirect(url_for('published_posts') if success else url_for('drafts_list'))

@app.route('/api/drafts/<draft_id>', methods=['DELETE'])
@login_required
def api_delete_draft(draft_id):
    ok, msg = delete_draft(session['user_email'], draft_id)
    if ok:
        return ('', 204)
    return {"error": msg}, 400

# ---------------- RUN ----------------
if __name__ == '__main__':
    # Run only when executed directly. When using flask run, FLASK app loading will import this module.
    app.run(debug=True)
