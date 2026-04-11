# WhatsInit: AI Health & Nutrition Analyzer 🍏🍔

**WhatsInit** is an intelligent, streamlined AI health application that takes the guesswork out of understanding what goes into your body. By leveraging the advanced multimodal vision capabilities of Google's Gemini 1.5 Professional model alongside Langchain, it analyzes the exact nutritional labels and ingredient blocks of any food product to generate a comprehensive, personalized health report. 

Whether you're trying to count your macros, avoid specific harmful ingredients, or simply want to know how healthy a snack really is, **WhatsInit** acts as your personal dietitian right inside your browser!

### ✨ Features
* **Overall Health Score:** Get a clear, color-coded health score (out of 100) assessing the product's overall safety and nutritional value.
* **Macronutrient Breakdown:** An interactive, simple-to-read pie chart separating out your good carbs, bad carbs, fats, and protein.
* **Granular Ingredient Analysis:** A detailed table parsing out each ingredient, its uses, potential side effects (and associated disease risks if consumed over a long period), and recommended maximum daily dosages.
* **Consumption Guide:** Instantly know exactly how many times a week it is safe to eat the product.

---

## 🚀 How to Use the App

Using **WhatsInit** is incredibly easy! There are absolutely no coding skills or complex installations required to check your food.

**Step-by-step Guide:**

1. **Access the App:** Open the live application link hosted on Streamlit Cloud in your browser.
2. **Prepare Your Images:** Take or download two clear, legible pictures of the food product you wish to analyze:
   - One picture clearly showing the **Ingredients List**.
   - One picture clearly showing the **Nutritional Information / Nutrition Facts label**.
3. **Upload the Ingredients:** Click on **"Browse files"** under the *Upload Ingredients List Image* section and upload your first photo.
4. **Upload the Nutrition Label:** Click on **"Browse files"** under the *Upload Nutritional Info Image* section and upload your second photo.
5. **Get Results:** Click the primary **Get Health Specs** button!
6. **Review your Report:** Wait a few moments while the Gemini vision models act as OCR and perform the data analysis. Scroll down to review your health score, interactive macro chart, side effect breakdown, and safe consumption recommendation! 

---

## 💻 Local Development

To run the application locally on your machine, start both the backend server and the frontend interface in separate terminals:

**1. Start the Backend**
```bash
python -m backend.main
```

**2. Start the Frontend**
```bash
python -m streamlit run frontend/app.py
```

---
*Note: This application provides AI-generated insights based on nutritional labels and is for informational purposes only. It should not be used as a substitute for professional medical advice or a certified dietitian.*
