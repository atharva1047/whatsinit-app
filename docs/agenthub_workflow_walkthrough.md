# WhatsInit + AgentHub: Step-by-Step Walkthrough

This guide walks a new user or developer through what happens under the hood in **WhatsInit** during two key flows:

1. **Signing in with AgentHub** (clicking **"Sign in with AH"**)
2. **Running a Health Analysis** (entering inputs and clicking **"Get Health Specs"**)

> **Environment Note:**
> By default (configured in `.env`), WhatsInit connects to:
> - **WhatsInit Frontend (Streamlit):** `http://localhost:8501/`
> - **AgentHub UI (Consent Screen):** `http://localhost:4200`
> - **AgentHub Backend API & Gateway:** `http://127.0.0.1:7000`

---

## Part 1: What Happens After Clicking "Sign in with AH"

### Overview

```text
User clicks "Sign in with AH" (Streamlit :8501)
  │
  ▼
1. Browser redirects to AgentHub Consent UI (:4200/oauth/authorize)
  │
  ▼
2. User approves access ──► AgentHub redirects back to :8501/?code=<AUTH_CODE>
  │
  ▼
3. Streamlit reads ?code= from URL query params
  │
  ▼
4. WhatsInit calls POST http://127.0.0.1:7000/api/AgentAuthorization/token
  │  (exchanges auth_code + clientSecret for access_token & service_names)
  │
  ▼
5. WhatsInit calls GET http://127.0.0.1:7000/api/auth/me
  │  (fetches user profile details using Bearer access_token)
  │
  ▼
6. Session state is saved, URL params cleared, and Sidebar updates to Signed-In view
```

---

### Step 1: Building the OAuth URL & Rendering the Button

When you are not yet signed in (`st.session_state.get("ah_token")` is empty), the Streamlit sidebar generates the AgentHub authorization URL and renders the **"Sign in with AH"** link button.

- **File:** `frontend/app.py` (lines 48–55)

```python
is_ah_authenticated = bool(st.session_state.get("ah_token"))

st.sidebar.title("AgentHub Integration")
if not is_ah_authenticated:
    auth_url = get_agenthub_auth_url()
    st.sidebar.link_button("Sign in with AH", auth_url, type="primary", use_container_width=True)
    st.sidebar.caption("Click to sign in via AgentHub and authorize WhatsInit to use your AI keys.")
```

- **File:** `backend/agenthub.py` (lines 13–27)

```python
CLIENT_ID = os.getenv("client_id", "...")
AGENTHUB_UI_URL = os.getenv("AGENTHUB_UI_URL", "http://localhost:4200").rstrip("/")
AGENTHUB_REDIRECT_URI = os.getenv("AGENTHUB_REDIRECT_URI", "http://localhost:8501/")

def get_agenthub_auth_url(redirect_uri: Optional[str] = None) -> str:
    r_uri = redirect_uri or AGENTHUB_REDIRECT_URI
    encoded_uri = urllib.parse.quote(r_uri, safe="")
    return f"{AGENTHUB_UI_URL}/oauth/authorize?agentId={CLIENT_ID}&redirectUri={encoded_uri}"
```

**What this does:** Clicking **"Sign in with AH"** navigates your browser to:
`http://localhost:4200/oauth/authorize?agentId=<CLIENT_ID>&redirectUri=http%3A%2F%2Flocalhost%3A8501%2F`

---

### Step 2: User Approves Access on AgentHub UI

1. The **AgentHub UI** (`http://localhost:4200/oauth/authorize`) displays the OAuth consent screen asking you to authorize **WhatsInit** to use your connected AI provider keys (without sharing your raw API keys).
2. Once you approve, AgentHub generates a temporary authorization code and redirects your browser back to `AGENTHUB_REDIRECT_URI` with `?code=<AUTH_CODE>` (or `?error=<REASON>` if denied).

---

### Step 3: Streamlit Captures the OAuth Callback

When the browser lands back on `http://localhost:8501/?code=...`, Streamlit reruns `frontend/app.py` from the top and reads the query parameters.

- **File:** `frontend/app.py` (lines 24–32)

```python
# Handle AgentHub OAuth callback (code returned in URL query parameters)
auth_code = st.query_params.get("code")
oauth_error = st.query_params.get("error")

if oauth_error:
    st.sidebar.error(f"AgentHub authorization error: {oauth_error}")
    st.query_params.clear()
```

---

### Step 4: Exchanging the Temporary Code for an Access Token

If `auth_code` is present, WhatsInit exchanges that short-lived code for a long-lived `access_token` and the list of AI services (`service_names`) you have configured in AgentHub.

- **File:** `frontend/app.py` (lines 32–38)

```python
if auth_code:
    try:
        with st.spinner("Authorizing with AgentHub..."):
            token_data = exchange_token_with_agenthub(auth_code)
            access_token = token_data["access_token"]
            st.session_state["ah_token"] = access_token
            st.session_state["ah_services"] = token_data.get("service_names", [])
```

- **File:** `backend/agenthub.py` (lines 30–61)

```python
def exchange_token_with_agenthub(auth_code: str, redirect_uri: Optional[str] = None) -> Dict[str, Any]:
    payload = {
        "clientId": CLIENT_ID,
        "clientSecret": CLIENT_SECRET,
        "code": auth_code,
        "redirectUri": redirect_uri or AGENTHUB_REDIRECT_URI,
        "grantType": "authorization_code"
    }

    url = f"{AGENTHUB_API_URL}/api/AgentAuthorization/token"
    with httpx.Client(timeout=30.0) as client:
        response = client.post(url, json=payload)
    ...
    data = response.json()
    return {
        "access_token": data.get("access_token"),
        "service_names": data.get("service_names", [])
    }
```

**API Called:**
- `POST http://127.0.0.1:7000/api/AgentAuthorization/token`
- **Request Body:** `{ "clientId", "clientSecret", "code", "redirectUri", "grantType": "authorization_code" }`
- **Response:** `{ "access_token": "...", "service_names": ["Gemini", "OpenAI"] }`

---

### Step 5: Fetching User Profile Details & Refreshing the UI

Next, WhatsInit extracts your `user_id` from the token and optionally queries AgentHub's `/api/auth/me` endpoint for your profile details (name, email). It then clears `?code=` from the browser URL and reruns the app.

- **File:** `frontend/app.py` (lines 39–45)

```python
            user_details = fetch_user_details_from_agenthub(access_token)
            st.session_state["ah_user"] = user_details
            st.query_params.clear()
            st.rerun()
```

- **File:** `backend/agenthub.py` (lines 64–88)

```python
def fetch_user_details_from_agenthub(access_token: str) -> Dict[str, Any]:
    user_id = access_token.split("-")[0] if "-" in access_token else "Unknown"
    user_details = {"user_id": user_id, "raw_token": access_token}

    try:
        headers = {"Authorization": f"Bearer {access_token}"}
        url = f"{AGENTHUB_API_URL}/api/auth/me"
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                profile = resp.json()
                user_details.update(profile)
    except Exception:
        pass

    return user_details
```

**API Called:**
- `GET http://127.0.0.1:7000/api/auth/me` with `Authorization: Bearer <access_token>`

---

### Step 6: Authenticated Sidebar & Settings State

After `st.rerun()`, `is_ah_authenticated` is `True`. The sidebar now:
1. Displays `✅ Signed in with AgentHub`, your name, email, `Account User ID`, and `Available AI Services`.
2. Provides a **"Sign out of AH"** button (which clears `ah_token`, `ah_services`, and `ah_user` from `st.session_state`).
3. Switches the **Settings** section to **"AgentHub Service Provider"** (`Gemini` or `OpenAI`), hiding the manual API key input because AgentHub injects your key server-side.

- **File:** `frontend/app.py` (lines 56–87)

```python
if is_ah_authenticated:
    ah_services = st.session_state.get("ah_services", ["Gemini", "OpenAI"])
    selectable_services = [s for s in ["Gemini", "OpenAI"] if s in ah_services] or ah_services or ["Gemini", "OpenAI"]
    provider = st.sidebar.selectbox("AgentHub Service Provider", selectable_services)
    st.sidebar.info("🔑 API Key is securely managed & injected by AgentHub Gateway.")
    model_name = "gemini-1.5-flash" if provider.lower() == "gemini" else "gpt-4o"
    api_key = None
```

---

## Part 2: What Happens When You Give an Input and Click "Get Health Specs"

### Overview

```text
User enters Product Name + uploads 2 images + clicks "Get Health Specs"
  │
  ▼
1. Validate product name & check local cache: saved_health_reports/<product_name>.json
  │  (If cached, load JSON & render immediately — no API call!)
  │
  ▼
2. Read uploaded image bytes & base64-encode both images
  │
  ▼
3. Build provider-specific payload (Gemini or OpenAI format) + ANALYSIS_PROMPT
  │
  ▼
4. Call POST http://127.0.0.1:7000/api/Gateway/call
  │  (AgentHub validates token, decrypts user's API key, calls Gemini/OpenAI, returns output_payload)
  │
  ▼
5. Extract text from output_payload, strip markdown fences, parse JSON
  │
  ▼
6. Save report to saved_health_reports/<product_name>.json
  │
  ▼
7. Render Health Score, Macronutrient Pie Chart, Ingredients Table & Safe Weekly Consumption
```

> **Architecture Note:** Although `backend/main.py` defines FastAPI routes (`/api/exchange-token` and `/analyze`), when you click **"Get Health Specs"** in the Streamlit UI, `frontend/app.py` directly imports and calls `get_health_analysis_via_agenthub()` from `backend/agenthub.py`.

---

### Step 1: Collecting User Inputs

In the main page, you provide three inputs:
1. **Product name** (e.g., `"Oreo"`)
2. **Upload Ingredients List Image** (`png`, `jpg`, or `jpeg`)
3. **Upload Nutritional Info Image** (`png`, `jpg`, or `jpeg`)

- **File:** `frontend/app.py` (lines 183–190)

```python
product_name = st.text_input("Product name")

col1, col2 = st.columns(2)
with col1:
    ingredients_file = st.file_uploader("Upload Ingredients List Image", type=["png", "jpg", "jpeg"])
with col2:
    nutrition_file = st.file_uploader("Upload Nutritional Info Image", type=["png", "jpg", "jpeg"])
```

---

### Step 2: Validation & Local Report Cache Check

When you click **"Get Health Specs"**, WhatsInit first checks:
1. Is `product_name` non-empty? If not, it shows an error.
2. Does `saved_health_reports/<product_name>.json` already exist? If **yes**, it loads that saved JSON and renders it immediately without calling AgentHub.
3. Otherwise, are both images uploaded? If **yes**, it reads their raw bytes and routes the request through AgentHub because `is_ah_authenticated` is `True`.

- **File:** `frontend/app.py` (lines 194–228)

```python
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

            if is_ah_authenticated:
                with st.spinner(f"Calling AgentHub Gateway ({provider})..."):
                    try:
                        data = get_health_analysis_via_agenthub(
                            ing_bytes=ing_bytes,
                            nut_bytes=nut_bytes,
                            service_name=provider,
                            access_token=st.session_state["ah_token"],
                            product_name=safe_name
                        )
                        st.success("Analysis Complete via AgentHub!")
                        st.divider()
                        render_report(data)
                    except Exception as e:
                        st.error(f"AgentHub Failed: {str(e)}")
```

---

### Step 3: Encoding Images & Formatting the Provider Payload

Inside `get_health_analysis_via_agenthub()`:
1. It loads `ANALYSIS_PROMPT` from `.streamlit/secrets.toml` (`st.secrets["ANALYSIS_PROMPT"]`). This prompt instructs the AI to OCR both images and return strict JSON containing `ingredients_analysis`, `macros`, `health_score`, and `safe_weekly_consumption`.
2. It base64-encodes `ing_bytes` and `nut_bytes`.
3. It formats `input_payload` to match the selected provider's native API schema (`Gemini` vs `OpenAI`).

- **File:** `backend/agenthub.py` (lines 120–188)

```python
def get_health_analysis_via_agenthub(
    ing_bytes: bytes,
    nut_bytes: bytes,
    service_name: str,
    access_token: str,
    product_name: Optional[str] = None
) -> Dict[str, Any]:
    import streamlit as st
    analysis_prompt = st.secrets["ANALYSIS_PROMPT"]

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
                        {"inline_data": {"mime_type": "image/png", "data": encoded_ing}},
                        {"inline_data": {"mime_type": "image/png", "data": encoded_nut}}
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
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded_ing}"}},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded_nut}"}}
                    ]
                }
            ]
        }
```

---

### Step 4: Calling the AgentHub Gateway API

WhatsInit sends the formatted `input_payload`, your `access_token`, `CLIENT_ID`, and `target_service` to AgentHub's Gateway endpoint.

- **File:** `backend/agenthub.py` (lines 91–117, 194–198)

```python
def call_agenthub_gateway(service_name: str, access_token: str, input_payload: dict) -> Dict[str, Any]:
    gateway_url = f"{AGENTHUB_API_URL}/api/Gateway/call"
    req_body = {
        "agentID": CLIENT_ID,
        "service_name": service_name,
        "access_token": access_token,
        "input_payload": input_payload
    }

    with httpx.Client(timeout=90.0) as client:
        response = client.post(gateway_url, json=req_body)
    ...
    return response.json()
```

**API Called:**
- `POST http://127.0.0.1:7000/api/Gateway/call`
- **What AgentHub Gateway does:**
  1. Validates `access_token` and verifies that the user authorized `agentID`.
  2. Fetches and decrypts the user's stored API key for `service_name` (`Gemini` or `OpenAI`).
  3. Proxies `input_payload` directly to the official AI provider API (Google Gemini or OpenAI).
  4. Returns `{ "agentID": "...", "service_name": "...", "output_payload": { ... } }`.

---

### Step 5: Extracting & Parsing the AI JSON Output

`get_health_analysis_via_agenthub()` pulls the raw text out of `output_payload` depending on the provider format, strips any ````json` / ```` markdown code fences, and parses it into a Python dictionary.

- **File:** `backend/agenthub.py` (lines 200–228)

```python
    output_payload = gateway_response.get("output_payload", {})

    if target_service.lower() == "gemini":
        candidates = output_payload.get("candidates", [])
        raw_text = candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
    elif target_service.lower() == "openai":
        choices = output_payload.get("choices", [])
        raw_text = choices[0].get("message", {}).get("content", "")

    content = raw_text.strip()
    if content.startswith("```json"):
        content = content[7:]
    if content.startswith("```"):
        content = content[3:]
    if content.endswith("```"):
        content = content[:-3]

    parsed_json = json.loads(content.strip())
```

---

### Step 6: Saving the Report Locally

If `product_name` was provided, the parsed JSON is saved to `saved_health_reports/<product_name>.json` so future lookups for the same product load instantly from disk.

- **File:** `backend/agenthub.py` (lines 230–238)

```python
    if product_name:
        reports_dir = os.path.join(BASE_DIR, "saved_health_reports")
        os.makedirs(reports_dir, exist_ok=True)
        parsed_json["product_name"] = product_name
        file_path = os.path.join(reports_dir, f"{product_name}.json")
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(parsed_json, f, indent=4)

    return parsed_json
```

---

### Step 7: Rendering the Health Report in Streamlit

Finally, `frontend/app.py` calls `render_report(data)` to display four visual sections:
1. **Overall Health Score:** Large color-coded score out of `100` (`red` ≤ 30, `yellow` ≤ 60, `green` > 60).
2. **Macronutrient Breakdown:** Interactive Plotly donut chart (`px.pie`) for `Good Carbs`, `Bad Carbs`, `Fats`, and `Protein`.
3. **Ingredients Analysis:** Structured table (`st.table`) showing `Ingredient`, `Uses`, `Side Effects`, and `Max Dosage`.
4. **Safe Weekly Consumption:** Summary banner (`Safe to Eat: X times a week`).

- **File:** `frontend/app.py` (lines 103–178)

```python
def render_report(data):
    score = float(data.get("health_score", 0))
    color = "red" if score <= 30 else "#f1c40f" if score <= 60 else "green"
    st.markdown(f"<h2 style='text-align: center;'>Overall Health Score</h2>", unsafe_allow_html=True)
    st.markdown(f"<h1 style='text-align: center; color: {color}; font-size: 80px;'>{int(score)}/100</h1>", unsafe_allow_html=True)
    ...
    fig = px.pie(df_macros, names='Nutrient', values='Amount (g)', hole=0.4, ...)
    st.plotly_chart(fig, width='stretch')
    ...
    st.table(df_ing)
    ...
    weekly_safe = data.get("safe_weekly_consumption", "Unknown")
    st.markdown(f"<h3 style='text-align: center;'>Safe to Eat: {weekly_safe} times a week</h3>", unsafe_allow_html=True)
```

---

## Summary of APIs Called

| Flow | Step | Method & Endpoint | Called From | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **Sign in with AH** | 1 | `GET http://localhost:4200/oauth/authorize` | Browser (`frontend/app.py`) | Opens AgentHub OAuth consent screen |
| **Sign in with AH** | 2 | `POST http://127.0.0.1:7000/api/AgentAuthorization/token` | `exchange_token_with_agenthub()` (`backend/agenthub.py`) | Exchanges temporary `code` for `access_token` & `service_names` |
| **Sign in with AH** | 3 | `GET http://127.0.0.1:7000/api/auth/me` | `fetch_user_details_from_agenthub()` (`backend/agenthub.py`) | Fetches user profile metadata (optional fallback) |
| **Get Health Specs** | 4 | `POST http://127.0.0.1:7000/api/Gateway/call` | `call_agenthub_gateway()` (`backend/agenthub.py`) | Proxies prompt + base64 images to Gemini/OpenAI using user's stored key |
