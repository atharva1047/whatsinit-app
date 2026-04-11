import streamlit as st
import pandas as pd
import plotly.express as px
import os
import json
import sys

# Ensure Python can find the root directory to import 'backend'
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

from backend.main import get_health_analysis
from backend.models import get_gemini_models, get_openai_models

st.set_page_config(page_title="WhatsInit", layout="wide")

st.sidebar.title("Settings")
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
        # 3. Ingredients Table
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

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
            with st.spinner("Analyzing with AI..."):
                try:
                    ing_bytes = ingredients_file.getvalue()
                    nut_bytes = nutrition_file.getvalue()
                    
                    data = get_health_analysis(
                        ing_bytes, 
                        nut_bytes, 
                        provider=provider, 
                        model_name=model_name, 
                        api_key=api_key if api_key else None,
                        product_name=safe_name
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
