from openai import OpenAI
from google import genai
import streamlit as st

def get_gemini_models(api_key=None):
    try:
        key = api_key if api_key else st.secrets.get("GEMINI_API_KEY")
        if not key:
            return ["gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash"]

        client = genai.Client(api_key=key)
        return [model.name.replace("models/", "") for model in client.models.list()]
    except Exception:
        return ["gemini-1.5-pro", "gemini-1.5-flash", "gemini-2.0-flash"]

def get_openai_models(api_key=None):
    try:
        key = api_key if api_key else st.secrets.get("OPENAI_API_KEY")
        if not key:
            return ["gpt-4o", "gpt-4-turbo", "gpt-4o-mini"]
        client = OpenAI(api_key=key)
        models = client.models.list()
        return sorted([m.id for m in models.data if "gpt" in m.id or "o1" in m.id or "o3" in m.id])
    except Exception:
        return ["gpt-4o", "gpt-4-turbo", "gpt-4o-mini"]