import streamlit as st
import pandas as pd

st.title("Home Security")
st.header("sensors data")
data= {"name": ["q3","q2"]}
df=pd.DataFrame(data)
st.dataframe(df)