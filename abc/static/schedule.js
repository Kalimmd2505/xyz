// small helper used by templates:
// scheduleDelete and form validation

async function scheduleDelete(postId){
    try {
        const resp = await fetch(`/api/scheduled/${postId}`, { method: 'DELETE' });
        if (resp.ok) return true;
        const json = await resp.json();
        alert(json.error || 'Failed to delete scheduled post.');
        return false;
    } catch (err) {
        console.error(err);
        alert('Network error while deleting. Try again.');
        return false;
    }
}

// If you use URL path different from /api/scheduled/<id>, change above accordingly.
// Also expose to window for inline calls:
window.scheduleDelete = scheduleDelete;

// client side validation for schedule form (optional)
document.addEventListener('DOMContentLoaded', function(){
    const scheduleForm = document.getElementById('schedule-form');
    if(scheduleForm){
        scheduleForm.addEventListener('submit', function(e){
            const dt = document.getElementById('scheduled_at').value;
            if (!dt) { alert('Please provide a schedule date and time.'); e.preventDefault(); return; }
            const scheduled = new Date(dt);
            const now = new Date();
            if (scheduled <= now) {
                alert('Please choose a future date/time to schedule the post.');
                e.preventDefault();
                return;
            }
            // optional: allow submission to proceed
        });
    }
});
