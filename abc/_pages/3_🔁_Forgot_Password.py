import streamlit as st
from utils.api_mock import reset_password
from utils.validators import is_valid_email, is_strong_password

def show(go_to):
    st.markdown("<style>div[data-testid='stSidebar'] {display: none;}</style>", unsafe_allow_html=True)

    st.title("🔁 Forgot Password")

    with st.form("reset_form"):
        email = st.text_input("Registered Email")
        new_password = st.text_input("New Password", type="password")
        confirm_password = st.text_input("Confirm Password", type="password")
        submitted = st.form_submit_button("Reset Password")

    if submitted:
        if not is_valid_email(email):
            st.error("Invalid email.")
        elif not is_strong_password(new_password):
            st.error("Password too weak.")
        elif new_password != confirm_password:
            st.error("Passwords do not match.")
        else:
            success, msg = reset_password(email, new_password)
            if success:
                st.success(msg)
                go_to("login")
            else:
                st.error(msg)

    if st.button("⬅️ Back to Login"):
        go_to("login")
