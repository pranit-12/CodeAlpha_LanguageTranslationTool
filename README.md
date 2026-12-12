# 🌐 Language Translation Tool

A modern, dark-themed **Language Translation Tool** built with **Python** and **Streamlit**, featuring a **multi-API fallback architecture** using **MyMemory** as the primary translation service and **Apertium** as a free fallback service for supported language pairs. Developed for the **CodeAlpha Artificial Intelligence Internship**.

---

## ✨ Features

- **21 Supported Languages**: Covers 11 Indian languages and 10 international languages.
- **Multi-API Fallback System**:
  - Checks a small built-in verified dictionary for common short words and greetings (`I`, `Hi`, `Hello`, `Thank you`, `Good morning` for English → Hindi and English → Telugu) before calling external APIs.
  - Attempts translation with **MyMemory** first for all other text, validating against empty, untranslated, or suspicious responses (such as ASCII acronyms returned for non-Latin scripts).
  - Automatically falls back to **Apertium** (`https://apertium.org/apy/translate`) when MyMemory fails or returns an unusable result and Apertium supports the requested pair.
  - Displays clear service status (`Translated using built-in dictionary.`, `Translated using MyMemory.`, `Translated using Apertium fallback.`, or `Translation unavailable.`).
- **Side-by-Side Interface**: Clean dark-themed layout with source and target language dropdowns, plus side-by-side input and output text areas.
- **Swap Languages**: One-click button (`⇄ Swap`) to swap source and target languages (and carry over translated text into the source box when present).
- **Copy & Download**:
  - **Copy Translation** button to copy translated text directly to your clipboard.
  - **Download Translation** button to save the output as a `.txt` file.
- **Clear Text**: Reset input, output, and status messages in one click.
- **Input Validation & Byte Counter**:
  - Automatically validates empty/whitespace-only input.
  - Validates that source and target languages are different.
  - Tracks UTF-8 byte length live (`500 bytes` max per request).

---

## 🛠️ Technologies Used

- **Python 3**
- **Streamlit** — Interactive web frontend
- **Requests** — HTTP client for REST API communication
- **MyMemory Translation API** — Primary free translation backend
- **Apertium APy** — Free open-source rule-based fallback translation backend

---

## 🌍 Supported Languages

### Indian Languages
1. English (`en`)
2. Hindi (`hi`)
3. Tamil (`ta`)
4. Telugu (`te`)
5. Malayalam (`ml`)
6. Kannada (`kn`)
7. Bengali (`bn`)
8. Marathi (`mr`)
9. Gujarati (`gu`)
10. Punjabi (`pa`)
11. Urdu (`ur`)

### International Languages
12. French (`fr`)
13. German (`de`)
14. Spanish (`es`)
15. Italian (`it`)
16. Portuguese (`pt`)
17. Russian (`ru`)
18. Japanese (`ja`)
19. Chinese (`zh-CN`)
20. Korean (`ko`)
21. Arabic (`ar`)

---

## 🔌 API Information & Limitations

### Primary Translation API — MyMemory
- **Endpoint**: `https://api.mymemory.translated.net/get`
- **Method**: `GET` (`q`, `langpair`)
- **Authentication**: None required for free tier.
- **Limitations**:
  - Maximum **500 UTF-8 bytes** per request.
  - Subject to anonymous daily usage quotas and rate limits (HTTP 429 / `quotaFinished`).

### Fallback Translation API — Apertium
- **Endpoints**:
  - Supported pairs discovery: `https://apertium.org/apy/listPairs`
  - Translation: `https://apertium.org/apy/translate` (`q`, `langpair` using ISO 639-3 codes)
- **Authentication**: None required (free public APy service).
- **Limitations**:
  - Apertium does **not** support all 21 languages. Among the 21 languages in this app, the public Apertium server supports **10 pairs**:
    - `en` ↔ `es` (`eng` ↔ `spa`)
    - `fr` ↔ `es` (`fra` ↔ `spa`)
    - `it` ↔ `es` (`ita` ↔ `spa`)
    - `pt` ↔ `es` (`por` ↔ `spa`)
    - `hi` ↔ `ur` (`hin` ↔ `urd`)
  - Unknown words may be prefixed with `*` by Apertium's rule-based engine.
  - If neither MyMemory nor Apertium supports a pair (or both are unavailable), the app displays a clear error message without fabricating translations.

---

## 📦 Installation

1. Navigate to the project folder:
   ```bash
   cd translator
   ```

2. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

---

## 🚀 How to Run

Start the Streamlit application with:

```bash
python -m streamlit run app.py
```

Streamlit will open the app in your default browser (typically at `http://localhost:8501`).

---

## 📁 Project Structure

```text
translator/
├── app.py
├── requirements.txt
└── README.md
```
