import os
import json
import base64
import urllib.parse
from typing import Optional, Dict, Any, List
from dotenv import load_dotenv
import httpx
from utils.logger import logger
from utils.helpers import write_to_file


# Load environment variables from .env
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))

CLIENT_ID = os.getenv("client_id", "9498c374-9588-469d-a24c-70fd15178cc0")
CLIENT_SECRET = os.getenv("client_secret", "ah_sec_WVa8JrQWbNdJsWv1sSvtnrnwXsjS7ndMJvNcQkpdAr0")
AGENTHUB_API_URL = os.getenv("AGENTHUB_API_URL", "http://127.0.0.1:7000").rstrip("/")
AGENTHUB_UI_URL = os.getenv("AGENTHUB_UI_URL", "http://localhost:4200").rstrip("/")
AGENTHUB_REDIRECT_URI = os.getenv("AGENTHUB_REDIRECT_URI", "http://localhost:8501/")


def get_agenthub_auth_url(redirect_uri: Optional[str] = None) -> str:
    """
    Builds the AgentHub OAuth authorization redirect URL.
    Redirects user to the AgentHub Angular UI consent screen.
    """
    r_uri = redirect_uri or AGENTHUB_REDIRECT_URI
    encoded_uri = urllib.parse.quote(r_uri, safe="")
    redirect_url = f"{AGENTHUB_UI_URL}/oauth/authorize?agentId={CLIENT_ID}&redirectUri={encoded_uri}"
    logger.info(f"Generated AgentHub Sign-In URL: {redirect_url}")
    return redirect_url


def exchange_token_with_agenthub(auth_code: str, redirect_uri: Optional[str] = None) -> Dict[str, Any]:
    """
    Exchanges the temporary authorization code returned by AgentHub for an access token.
    Calls POST /api/AgentAuthorization/token on AgentHub backend.
    """
    payload = {
        "clientId": CLIENT_ID,
        "clientSecret": CLIENT_SECRET,
        "code": auth_code,
        "redirectUri": redirect_uri or AGENTHUB_REDIRECT_URI,
        "grantType": "authorization_code"
    }

    logger.info(f"input to exchange_token_with_agenthub: {auth_code}")

    url = f"{AGENTHUB_API_URL}/api/AgentAuthorization/token"
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, json=payload)
    except Exception as e:
        raise Exception(f"AgentHub connection failed at token exchange ({url}): {str(e)}")

    if response.status_code != 200:
        try:
            err_detail = response.json().get("detail", response.text)
        except Exception:
            err_detail = response.text
        raise Exception(f"AgentHub token exchange failed ({response.status_code}): {err_detail}")

    data = response.json()

    logger.info(f"Output received from exchange_token_with_agenthub: {data}")

    return {
        "access_token": data.get("access_token"),
        "service_names": data.get("service_names", []),
        "user": data.get("user") or {}
    }


def call_agenthub_gateway(service_name: str, access_token: str, input_payload: dict) -> Dict[str, Any]:
    """
    Calls AgentHub Gateway to proxy the AI call with the user's stored decrypted API key.
    Calls POST /api/Gateway/call on AgentHub backend.
    """
    gateway_url = f"{AGENTHUB_API_URL}/api/Gateway/call"
    req_body = {
        "agentID": CLIENT_ID,
        "service_name": service_name,
        "access_token": access_token,
        "input_payload": input_payload
    }

    try:
        with httpx.Client(timeout=90.0) as client:
            response = client.post(gateway_url, json=req_body)
    except Exception as e:
        raise Exception(f"AgentHub Gateway connection failed ({gateway_url}): {str(e)}")

    if response.status_code != 200:
        try:
            err_detail = response.json().get("detail", response.text)
        except Exception:
            err_detail = response.text
        raise Exception(f"AgentHub Gateway Error ({response.status_code}): {err_detail}")

    return response.json()


def get_health_analysis_via_agenthub(
    ing_bytes: bytes,
    nut_bytes: bytes,
    service_name: str,
    access_token: str,
    product_name: Optional[str] = None
) -> Dict[str, Any]:
    """
    Executes the health & nutrition analysis by routing through AgentHub Gateway.
    Formats the request payload according to the target service provider.
    """
    import streamlit as st

    # Fetch prompt
    try:
        analysis_prompt = st.secrets["ANALYSIS_PROMPT"]
    except Exception:
        from backend.prompts import ANALYSIS_PROMPT as fallback_prompt
        analysis_prompt = fallback_prompt

    encoded_ing = base64.b64encode(ing_bytes).decode("utf-8")
    encoded_nut = base64.b64encode(nut_bytes).decode("utf-8")

    service_lower = service_name.strip().lower()

    if service_lower in ["gemini", "google-gemini", "google"]:
        target_service = "Gemini"
        input_payload = {
            "contents": [
                {
                    "parts": [
                        {"text": analysis_prompt},
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": encoded_ing
                            }
                        },
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": encoded_nut
                            }
                        }
                    ]
                }
            ]
        }
    elif service_lower in ["openai", "gpt-4o"]:
        target_service = "OpenAI"
        input_payload = {
            "model": "gpt-4o",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": analysis_prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{encoded_ing}"}
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{encoded_nut}"}
                        }
                    ]
                }
            ]
        }
    else:
        # Default fallback to Gemini
        target_service = service_name

    logger.info(
    f"Input to get_health_analysis_via_agenthub: product_name={product_name}, "
    f"service_name={service_name}, ing_bytes_len={len(ing_bytes)}, nut_bytes_len={len(nut_bytes)}")

    # Call Gateway
    gateway_response = call_agenthub_gateway(
        service_name=target_service,
        access_token=access_token,
        input_payload=input_payload
    )

    output_payload = gateway_response.get("output_payload", {})

    # Extract text from provider-specific response
    if target_service.lower() == "gemini":
        candidates = output_payload.get("candidates", [])
        if not candidates:
            raise Exception(f"AgentHub Gemini response missing candidates: {output_payload}")
        raw_text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
    elif target_service.lower() == "openai":
        choices = output_payload.get("choices", [])
        if not choices:
            raise Exception(f"AgentHub OpenAI response missing choices: {output_payload}")
        raw_text = choices[0].get("message", {}).get("content", "")
    else:
        # Generic fallback
        raw_text = output_payload.get("raw_text", str(output_payload))

    content = raw_text.strip()
    if content.startswith("```json"):
        content = content[7:]
    if content.startswith("```"):
        content = content[3:]
    if content.endswith("```"):
        content = content[:-3]

    try:
        parsed_json = json.loads(content.strip())
    except Exception as e:
        raise Exception(f"Failed to parse JSON response from AgentHub output: {str(e)} - Raw text: {content}")

    if product_name:
        reports_dir = os.path.join(BASE_DIR, "saved_health_reports")
        os.makedirs(reports_dir, exist_ok=True)
        parsed_json["product_name"] = product_name
        file_path = os.path.join(reports_dir, f"{product_name}.json")
        write_to_file(file_path=file_path, content=parsed_json)

    return parsed_json
