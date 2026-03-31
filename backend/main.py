import os
import json
import base64
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
import streamlit as st

app = FastAPI(title="WhatsInit API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def get_health_analysis(ing_bytes: bytes, nut_bytes: bytes, provider: str = "Google-gemini", model_name: str = None, api_key: str = None, product_name: str = None) -> dict:
    ANALYSIS_PROMPT = st.secrets["ANALYSIS_PROMPT"]
    if provider == "Google-gemini":
        final_api_key = api_key if api_key else st.secrets.get("GEMINI_API_KEY")
        final_model_name = model_name if model_name else st.secrets.get("GEMINI_MODEL_NAME", "gemini-1.5-pro")
        llm = ChatGoogleGenerativeAI(model=final_model_name, api_key=final_api_key)
    else:
        final_api_key = api_key if api_key else st.secrets.get("OPENAI_API_KEY")
        final_model_name = model_name if model_name else "gpt-4o"
        llm = ChatOpenAI(model=final_model_name, api_key=final_api_key)
    
    encoded_ing = base64.b64encode(ing_bytes).decode("utf-8")
    encoded_nut = base64.b64encode(nut_bytes).decode("utf-8")

    message = HumanMessage(
        content=[
            {"type": "text", "text": ANALYSIS_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded_ing}"}},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded_nut}"}},
        ]
    )
    
    try:
        response = llm.invoke([message])
        # print("response: ", response)
        content = response.content.strip()
        # Remove markdown code blocks if present
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        
        parsed_json = json.loads(content.strip())
        
        if product_name:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            reports_dir = os.path.join(base_dir, "saved_health_reports")
            os.makedirs(reports_dir, exist_ok=True)
            
            parsed_json["product_name"] = product_name
            
            file_path = os.path.join(reports_dir, f"{product_name}.json")
            with open(file_path, "w") as f:
                json.dump(parsed_json, f, indent=4)
                
        return parsed_json
    except Exception as e:
        raise Exception(f"Failed to process analysis from Gemini: {str(e)} - Raw output: {content if 'content' in locals() else 'None'}")

@app.post("/analyze")
async def analyze_product(
    ingredients_img: UploadFile = File(...),
    nutrition_img: UploadFile = File(...)
):
    try:
        ing_bytes = await ingredients_img.read()
        nut_bytes = await nutrition_img.read()
        
        analysis_result = get_gemini_analysis(ing_bytes, nut_bytes)
        return analysis_result
    except Exception as e:
        print(f"Error in /analyze: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
