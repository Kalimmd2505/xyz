import streamlit as st

def show(go_to):
    st.markdown("<style>div[data-testid='stSidebar'] {display: none;}</style>", unsafe_allow_html=True)

    st.title("📊 SMMS Dashboard")

    st.write(f"Welcome, **{st.session_state.user_email}** 👋")
    st.markdown("This is your dashboard area where analytics and posts will appear.")

    if st.button("🚪 Logout"):
        st.session_state.logged_in = False
        st.session_state.user_email = None
        go_to("login")
