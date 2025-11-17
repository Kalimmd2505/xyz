import streamlit as st
from utils.api_mock import login_user
from utils.validators import is_valid_email

def show(go_to):
    st.markdown("<style>div[data-testid='stSidebar'] {display: none;}</style>", unsafe_allow_html=True)

    st.title("🔐 User Login")

    with st.form("login_form"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Login")

    if submitted:
        if not is_valid_email(email):
            st.error("Invalid email format.")
        else:
            success, msg = login_user(email, password)
            if success:
                st.session_state.logged_in = True
                st.session_state.user_email = email
                go_to("dashboard")
            else:
                st.error(msg)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("📝 Register"):
            go_to("register")
    with col2:
        if st.button("Forgot Password?"):
            go_to("forgot")
