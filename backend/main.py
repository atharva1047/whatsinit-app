import os
import json
import base64
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI
import streamlit as st

from backend.agenthub import (
    get_agenthub_auth_url,
    exchange_token_with_agenthub,
    get_health_analysis_via_agenthub,
)
from utils.logger import logger
from utils.helpers import write_to_file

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
            write_to_file(file_path=file_path, content=parsed_json)
                
        return parsed_json
    except Exception as e:
        raise Exception(f"Failed to process analysis from Gemini: {str(e)} - Raw output: {content if 'content' in locals() else 'None'}")

@app.get("/api/auth-url")
async def auth_url_endpoint(redirect_uri: Optional[str] = None):
    """
    Returns the AgentHub OAuth authorization redirect URL.
    """
    return {"auth_url": get_agenthub_auth_url(redirect_uri)}

@app.post("/api/auth-error")
async def auth_error_endpoint(error: str):
    """
    Logs AgentHub authorization errors on the backend.
    """
    logger.error(f"AgentHub authorization error received: {error}")
    return {"status": "logged"}

@app.post("/api/exchange-token")
async def exchange_token_endpoint(auth_code: str, redirect_uri: Optional[str] = None):
    """
    Exchanges temporary auth code with AgentHub.
    """
    try:
        return exchange_token_with_agenthub(auth_code, redirect_uri)
    except Exception as e:
        logger.error(f"AgentHub Authentication Failed: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/analyze-agenthub")
async def analyze_via_agenthub_endpoint(
    ingredients_img: UploadFile = File(...),
    nutrition_img: UploadFile = File(...),
    service_name: str = Form(...),
    access_token: str = Form(...),
    product_name: Optional[str] = Form(None),
):
    """
    Proxies health analysis through AgentHub Gateway.
    """
    try:
        ing_bytes = await ingredients_img.read()
        nut_bytes = await nutrition_img.read()
        return get_health_analysis_via_agenthub(
            ing_bytes=ing_bytes,
            nut_bytes=nut_bytes,
            service_name=service_name,
            access_token=access_token,
            product_name=product_name or None,
        )
    except Exception as e:
        logger.error(f"AgentHub analysis failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/analyze")
async def analyze_product(
    ingredients_img: UploadFile = File(...),
    nutrition_img: UploadFile = File(...),
    provider: str = Form("Google-gemini"),
    model_name: Optional[str] = Form(None),
    api_key: Optional[str] = Form(None),
    product_name: Optional[str] = Form(None),
):
    try:
        ing_bytes = await ingredients_img.read()
        nut_bytes = await nutrition_img.read()
        
        analysis_result = get_health_analysis(
            ing_bytes,
            nut_bytes,
            provider=provider,
            model_name=model_name or None,
            api_key=api_key or None,
            product_name=product_name or None,
        )
        return analysis_result
    except Exception as e:
        logger.error(f"Error in /analyze: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

