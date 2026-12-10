import streamlit as st
from datetime import datetime

@st.cache_data
def load_time():
    return datetime.now().strftime("%H:%M:%S")

st.title("ARGUS hello")
st.write("Script ran at:", datetime.now().strftime("%H:%M:%S"))
st.write("Cached value from:", load_time())
x = st.slider("Move me", 0, 100, 50)
st.write("Slider value:", x)