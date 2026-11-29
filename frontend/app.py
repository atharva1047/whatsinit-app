import streamlit as st
import pandas as pd
import plotly.express as px
import os
import json
import sys
import requests

# Ensure Python can find the root directory to import 'backend'
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

from backend.models import get_gemini_models, get_openai_models

BACKEND_API_URL = os.getenv("BACKEND_API_URL", "http://127.0.0.1:8000").rstrip("/")


def _backend_request(method: str, path: str, **kwargs) -> dict:
    """Send an HTTP request to the FastAPI backend and return JSON or raise its error detail."""
    url = f"{BACKEND_API_URL}{path}"
    resp = requests.request(method, url, **kwargs)
    if not resp.ok:
        try:
            detail = resp.json().get("detail", resp.text)
        except Exception:
            detail = resp.text
        raise Exception(detail)
    return resp.json()


st.set_page_config(page_title="WhatsInit", layout="wide")

# Handle AgentHub OAuth callback (code returned in URL query parameters)
auth_code = st.query_params.get("code")
oauth_error = st.query_params.get("error")

if oauth_error:
    try:
        _backend_request("POST", "/api/auth-error", params={"error": oauth_error}, timeout=5)
    except Exception:
        pass
    st.sidebar.error(f"AgentHub authorization error: {oauth_error}")
    st.query_params.clear()

if auth_code:
    try:
        with st.spinner("Authorizing with AgentHub..."):
            user_and_agent_info = _backend_request(
                "POST", "/api/exchange-token", params={"auth_code": auth_code}, timeout=35
            )
            access_token = user_and_agent_info["access_token"]
            st.session_state["ah_token"] = access_token
            st.session_state["ah_services"] = user_and_agent_info.get("service_names", [])
            user_details = user_and_agent_info["user"]
            st.session_state["ah_user"] = user_details
            st.query_params.clear()
            st.rerun()
    except Exception as e:
        st.sidebar.error(f"AgentHub Authentication Failed: {str(e)}")
        st.query_params.clear()

# Sidebar: AgentHub Connection & Status
is_ah_authenticated = bool(st.session_state.get("ah_token"))

st.sidebar.title("AgentHub Integration")
if not is_ah_authenticated:
    if not st.session_state.get("ah_auth_url"):
        st.session_state["ah_auth_url"] = _backend_request("GET", "/api/auth-url", timeout=10)["auth_url"]
    auth_url = st.session_state["ah_auth_url"]
    st.sidebar.link_button("Sign in with AH", auth_url, type="primary", use_container_width=True)
    st.sidebar.caption("Click to sign in via AgentHub and authorize WhatsInit to use your AI keys.")
    st.sidebar.divider()
else:
    user_info = st.session_state.get("ah_user", {})
    user_id = user_info.get("id") or user_info.get("user_id", "Unknown")
    email = user_info.get("email")
    first_name = user_info.get("firstName") or user_info.get("first_name")
    last_name = user_info.get("lastName") or user_info.get("last_name")

    st.sidebar.success("✅ Signed in with AgentHub")
    if first_name or last_name:
        st.sidebar.markdown(f"**Hello** {first_name or ''} {last_name or ''}".strip())

    ah_services = st.session_state.get("ah_services", [])
    if ah_services:
        st.sidebar.markdown(f"**Available AI Services:** {', '.join(ah_services)}")

    if st.sidebar.button("Sign out of AH", use_container_width=True):
        for k in ["ah_token", "ah_services", "ah_user", "ah_auth_url"]:
            st.session_state.pop(k, None)
        st.rerun()
    st.sidebar.divider()

st.sidebar.title("Settings")
if is_ah_authenticated:
    ah_services = st.session_state.get("ah_services", ["Gemini", "OpenAI"])
    selectable_services = [s for s in ["Gemini", "OpenAI"] if s in ah_services] or ah_services or ["Gemini", "OpenAI"]
    provider = st.sidebar.selectbox("AgentHub Service Provider", selectable_services)
    st.sidebar.info("🔑 API Key is securely managed & injected by AgentHub Gateway.")
    model_name = "gemini-1.5-flash" if provider.lower() == "gemini" else "gpt-4o"
    api_key = None
else:
    provider = st.sidebar.selectbox("Service Provider", ["Google-gemini", "openAI"])
    api_key = st.sidebar.text_input("API Key", type="password", help="Leave blank to use default secrets.")

    if provider == "Google-gemini":
        models = get_gemini_models(api_key if api_key else None)
        default_model = "gemini-1.5-pro"
    else:
        models = get_openai_models(api_key if api_key else None)
        default_model = "gpt-4o"

    default_index = models.index(default_model) if default_model in models else 0
    model_name = st.sidebar.selectbox("Model Name", models, index=default_index)


def render_report(data):
    # 1. Health Score
    score = float(data.get("health_score", 0))
    color = "red" if score <= 30 else "#f1c40f" if score <= 60 else "green"
    
    st.markdown(f"<h2 style='text-align: center;'>Overall Health Score</h2>", unsafe_allow_html=True)
    st.markdown(f"<h1 style='text-align: center; color: {color}; font-size: 80px;'>{int(score)}/100</h1>", unsafe_allow_html=True)
    st.divider()
    
    col_chart, col_table = st.columns([1, 2])
    
    with col_chart:
        # 2. Pie Chart
        st.subheader("Macronutrient Breakdown")
        macros = data.get("macros", {})
        
        mac_keys = ["good_carbs", "bad_carbs", "fats", "protein"]
        mac_labels = ["Good Carbs", "Bad Carbs", "Fats", "Protein"]
        mac_values = [macros.get(k, 0) for k in mac_keys]
        
        clean_values = []
        for val in mac_values:
            try:
                if isinstance(val, str):
                    import re
                    v = re.findall(r"[-+]?(?:\d*\.\d+|\d+)", val)
                    clean_values.append(float(v[0]) if v else 0.0)
                else:
                    clean_values.append(float(val))
            except:
                clean_values.append(0.0)

        macro_data = {
            "Nutrient": mac_labels,
            "Amount (g)": clean_values
        }
        
        df_macros = pd.DataFrame(macro_data)
        
        if sum(clean_values) > 0:
            fig = px.pie(df_macros, names='Nutrient', values='Amount (g)', hole=0.4, 
                         color='Nutrient',
                         color_discrete_map={
                             "Good Carbs": "#2ecc71",
                             "Bad Carbs": "#e74c3c",
                             "Fats": "#f1c40f",
                             "Protein": "#3498db"
                         })
            st.plotly_chart(fig, width='stretch')
        else:
            st.info("No valid macronutrient data to plot.")
    
    with col_table:
        # 3. Ingredients Analysis
        st.subheader("Ingredients Analysis")
        ingredients = data.get("ingredients_analysis", [])
        if ingredients:
            df_ing = pd.DataFrame(ingredients)
            rename_map = {
                "ingredient": "Ingredient",
                "uses": "Uses",
                "side_effects": "Side Effects",
                "max_dosage": "Max Dosage"
            }
            existing_cols = {k: v for k, v in rename_map.items() if k in df_ing.columns}
            df_ing.rename(columns=existing_cols, inplace=True)
            st.table(df_ing)
        else:
            st.write("No ingredients data found in response.")

    st.divider()
    
    # 4. Safe Weekly Consumption
    weekly_safe = data.get("safe_weekly_consumption", "Unknown")
    st.markdown(f"<h3 style='text-align: center;'>Safe to Eat: {weekly_safe} times a week</h3>", unsafe_allow_html=True)


st.title("WhatsInit: AI Health & Nutrition Analyzer 🍏🍔")
st.write("Upload your product's ingredient list and nutritional label to get a comprehensive health analysis.")

product_name = st.text_input("Product name")

col1, col2 = st.columns(2)
with col1:
    ingredients_file = st.file_uploader("Upload Ingredients List Image", type=["png", "jpg", "jpeg"])
with col2:
    nutrition_file = st.file_uploader("Upload Nutritional Info Image", type=["png", "jpg", "jpeg"])

REPORTS_DIR = os.path.join(BASE_DIR, "saved_health_reports")
os.makedirs(REPORTS_DIR, exist_ok=True)

if st.button("Get Health Specs", type="primary"):
    if not product_name.strip():
        st.error("Please enter a Product name.")
    else:
        safe_name = product_name.strip()
        report_path = os.path.join(REPORTS_DIR, f"{safe_name}.json")
        
        if os.path.exists(report_path):
            st.success(f"Loaded successfully saved report for '{safe_name}'!")
            st.divider()
            with open(report_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            render_report(data)
        elif ingredients_file is None or nutrition_file is None:
            st.error("Please upload both images to generate a new report.")
        else:
            ing_bytes = ingredients_file.getvalue()
            nut_bytes = nutrition_file.getvalue()
            upload_files = {
                "ingredients_img": (ingredients_file.name, ing_bytes, ingredients_file.type or "image/png"),
                "nutrition_img": (nutrition_file.name, nut_bytes, nutrition_file.type or "image/png"),
            }

            if is_ah_authenticated:
                with st.spinner(f"Calling AgentHub Gateway ({provider})..."):
                    try:
                        data = _backend_request(
                            "POST",
                            "/api/analyze-agenthub",
                            files=upload_files,
                            data={
                                "service_name": provider,
                                "access_token": st.session_state["ah_token"],
                                "product_name": safe_name,
                            },
                            timeout=100,
                        )

                        st.success("Analysis Complete via AgentHub!")
                        st.divider()
                        render_report(data)
                    except Exception as e:
                        # If at any point AH fails, stop there and say so
                        st.error(f"AgentHub Failed: {str(e)}")
            else:
                with st.spinner("Analyzing with AI..."):
                    try:
                        data = _backend_request(
                            "POST",
                            "/analyze",
                            files=upload_files,
                            data={
                                "provider": provider,
                                "model_name": model_name,
                                "api_key": api_key or "",
                                "product_name": safe_name,
                            },
                            timeout=100,
                        )
                        st.success("Analysis Complete!")
                        st.divider()
                        render_report(data)
                    except Exception as e:
                        st.error(f"An error occurred: {e}")

st.divider()
st.subheader("Saved Reports")

if os.path.exists(REPORTS_DIR):
    saved_files = sorted([f for f in os.listdir(REPORTS_DIR) if f.endswith('.json')])
    if saved_files:
        col_name, col_score, col_action = st.columns([2, 1, 1])
        with col_name:
            st.markdown("**Product Name**")
        with col_score:
            st.markdown("**Health Score**")
        with col_action:
            st.markdown("**Action**")
            
        for f_name in saved_files:
            file_path = os.path.join(REPORTS_DIR, f_name)
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    r_data = json.load(f)
                
                prod_name = r_data.get("product_name", f_name.replace(".json", ""))
                score = str(r_data.get("health_score", "N/A"))
                
                col_n, col_s, col_a = st.columns([2, 1, 1])
                col_n.write(prod_name)
                col_s.write(score)
                if col_a.button("Show report", key=f"btn_{f_name}"):
                    st.success(f"Showing report for {prod_name}")
                    render_report(r_data)
            except Exception as e:
                pass
    else:
        st.write("No reports saved yet.")
else:
    st.write("No reports saved yet.")
