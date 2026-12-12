"""Language Translation Tool with MyMemory primary API and Apertium fallback."""

from __future__ import annotations

import html
import json
import time
from typing import Dict, Optional, Set, Tuple

import requests
import streamlit as st
import streamlit.components.v1 as components

MYMEMORY_API_URL = "https://api.mymemory.translated.net/get"
APERTIUM_TRANSLATE_URL = "https://apertium.org/apy/translate"
APERTIUM_PAIRS_URL = "https://apertium.org/apy/listPairs"
MAX_INPUT_BYTES = 500
REQUEST_TIMEOUT_SECONDS = 10
APERTIUM_CACHE_TTL_SECONDS = 3600

# 21 supported languages (11 Indian + 10 International)
LANGUAGES: Dict[str, str] = {
    # Indian Languages
    "English (en)": "en",
    "Hindi (hi)": "hi",
    "Tamil (ta)": "ta",
    "Telugu (te)": "te",
    "Malayalam (ml)": "ml",
    "Kannada (kn)": "kn",
    "Bengali (bn)": "bn",
    "Marathi (mr)": "mr",
    "Gujarati (gu)": "gu",
    "Punjabi (pa)": "pa",
    "Urdu (ur)": "ur",
    # International Languages
    "French (fr)": "fr",
    "German (de)": "de",
    "Spanish (es)": "es",
    "Italian (it)": "it",
    "Portuguese (pt)": "pt",
    "Russian (ru)": "ru",
    "Japanese (ja)": "ja",
    "Chinese (zh-CN)": "zh-CN",
    "Korean (ko)": "ko",
    "Arabic (ar)": "ar",
}

LANGUAGE_OPTIONS = list(LANGUAGES.keys())

# Mapping from app language codes to Apertium ISO 639-3 codes
APP_TO_APERTIUM_CODE: Dict[str, str] = {
    "en": "eng",
    "hi": "hin",
    "ta": "tam",
    "te": "tel",
    "ml": "mal",
    "kn": "kan",
    "bn": "ben",
    "mr": "mar",
    "gu": "guj",
    "pa": "pan",
    "ur": "urd",
    "fr": "fra",
    "de": "deu",
    "es": "spa",
    "it": "ita",
    "pt": "por",
    "ru": "rus",
    "ja": "jpn",
    "zh-CN": "zho",
    "ko": "kor",
    "ar": "ara",
}

APERTIUM_TO_APP_CODE: Dict[str, str] = {v: k for k, v in APP_TO_APERTIUM_CODE.items()}

NON_LATIN_SCRIPT_CODES: Set[str] = {
    "hi",
    "ta",
    "te",
    "ml",
    "kn",
    "bn",
    "mr",
    "gu",
    "pa",
    "ur",
    "ru",
    "ja",
    "zh-CN",
    "ko",
    "ar",
}

# Verified offline dictionary for common greetings and short phrases
OFFLINE_GREETINGS: Dict[Tuple[str, str, str], str] = {
    ("en", "hi", "i"): "मैं",
    ("en", "te", "i"): "నేను",
    ("en", "hi", "hi"): "नमस्ते",
    ("en", "te", "hi"): "హాయ్",
    ("en", "hi", "hello"): "नमस्ते",
    ("en", "te", "hello"): "నమస్కారం",
    ("en", "hi", "thank you"): "धन्यवाद",
    ("en", "te", "thank you"): "ధన్యవాదాలు",
    ("en", "hi", "good morning"): "सुप्रभात",
    ("en", "te", "good morning"): "శుభోదయం",
}

_apertium_pairs_cache: Optional[Set[Tuple[str, str]]] = None
_apertium_pairs_cached_at: float = 0.0


def lookup_offline_greeting(text: str, source_code: str, target_code: str) -> Optional[str]:
    """Return a verified offline translation for common greetings if available."""
    normalized = " ".join(text.split()).casefold()
    return OFFLINE_GREETINGS.get((source_code, target_code, normalized))


def is_suspicious_translation(
    source_text: str,
    translated_text: str,
    source_code: str,
    target_code: str,
) -> bool:
    """Detect clearly invalid API outputs such as ASCII acronyms for non-Latin scripts."""
    candidate = translated_text.strip()
    if not candidate:
        return True

    if target_code in NON_LATIN_SCRIPT_CODES and candidate.isascii():
        return True

    if any(ch.isalpha() for ch in source_text) and not any(ch.isalpha() for ch in candidate):
        return True

    return False


def get_utf8_byte_length(text: str) -> int:
    """Return the UTF-8 encoded byte length of the given text."""
    return len(text.encode("utf-8"))


def get_supported_apertium_pairs(force_refresh: bool = False) -> Tuple[bool, Set[Tuple[str, str]], str]:
    """Fetch supported language pairs from the public Apertium APy endpoint.

    Returns:
        Tuple of (is_available, supported_app_pairs, status_message).
    """
    global _apertium_pairs_cache, _apertium_pairs_cached_at

    now = time.time()
    if (
        not force_refresh
        and _apertium_pairs_cache is not None
        and (now - _apertium_pairs_cached_at) < APERTIUM_CACHE_TTL_SECONDS
    ):
        return True, _apertium_pairs_cache, "Loaded cached Apertium pairs."

    try:
        response = requests.get(APERTIUM_PAIRS_URL, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.exceptions.Timeout:
        return False, set(), "Apertium service timed out while checking supported pairs."
    except requests.exceptions.ConnectionError:
        return False, set(), "Unable to connect to Apertium service."
    except requests.exceptions.RequestException as exc:
        return False, set(), f"Apertium network error: {exc}"

    if response.status_code != 200:
        return False, set(), f"Apertium pairs endpoint returned HTTP {response.status_code}."

    try:
        payload = response.json()
    except (ValueError, json.JSONDecodeError):
        return False, set(), "Invalid JSON received from Apertium pairs endpoint."

    if not isinstance(payload, dict) or not isinstance(payload.get("responseData"), list):
        return False, set(), "Unexpected response format from Apertium pairs endpoint."

    supported: Set[Tuple[str, str]] = set()
    for entry in payload["responseData"]:
        if not isinstance(entry, dict):
            continue
        src_iso = entry.get("sourceLanguage")
        tgt_iso = entry.get("targetLanguage")
        if src_iso in APERTIUM_TO_APP_CODE and tgt_iso in APERTIUM_TO_APP_CODE:
            supported.add((APERTIUM_TO_APP_CODE[src_iso], APERTIUM_TO_APP_CODE[tgt_iso]))

    _apertium_pairs_cache = supported
    _apertium_pairs_cached_at = now
    return True, supported, "Fetched Apertium supported pairs."


def translate_with_mymemory(text: str, source_code: str, target_code: str) -> Tuple[bool, str, str]:
    """Translate text using the primary MyMemory Translation API.

    Returns:
        Tuple of (success, translated_text_or_empty, status_message).
    """
    params = {
        "q": text,
        "langpair": f"{source_code}|{target_code}",
    }

    try:
        response = requests.get(
            MYMEMORY_API_URL,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return False, "", "MyMemory request timed out."
    except requests.exceptions.ConnectionError:
        return False, "", "Unable to connect to MyMemory (check your internet connection)."
    except requests.exceptions.RequestException as exc:
        return False, "", f"MyMemory network error: {exc}"

    if response.status_code == 429:
        return False, "", "MyMemory rate limit reached (HTTP 429)."

    if response.status_code != 200:
        return False, "", f"MyMemory returned HTTP status {response.status_code}."

    try:
        payload = response.json()
    except (ValueError, json.JSONDecodeError):
        return False, "", "MyMemory returned an invalid JSON response."

    if not isinstance(payload, dict):
        return False, "", "MyMemory returned an unexpected response format."

    if payload.get("quotaFinished") is True:
        return False, "", "MyMemory daily free translation quota exceeded."

    response_status = payload.get("responseStatus")
    response_details = str(payload.get("responseDetails") or "").strip()
    response_data = payload.get("responseData")

    if response_status == 429:
        return False, "", "MyMemory rate limit or daily quota exceeded."

    if response_status != 200:
        detail_lower = response_details.lower()
        if "invalid language pair" in detail_lower or "not supported" in detail_lower:
            return (
                False,
                "",
                f"MyMemory does not support {source_code} -> {target_code}.",
            )
        error_msg = response_details or f"API error (status {response_status})."
        return False, "", f"MyMemory error: {error_msg}"

    if not isinstance(response_data, dict):
        return False, "", "MyMemory response is missing translation data."

    translated = response_data.get("translatedText")
    if not isinstance(translated, str) or not translated.strip():
        return False, "", "MyMemory returned an empty translation."

    if "MYMEMORY WARNING" in translated.upper():
        return False, "", "MyMemory free usage quota warning received."

    decoded_translation = html.unescape(translated.strip())
    return True, decoded_translation, "Translated using MyMemory."


def translate_with_apertium(text: str, source_code: str, target_code: str) -> Tuple[bool, str, str]:
    """Translate text using the public Apertium APy fallback service.

    Returns:
        Tuple of (success, translated_text_or_empty, status_message).
    """
    available, supported_pairs, pairs_msg = get_supported_apertium_pairs()
    if not available:
        return False, "", pairs_msg

    if (source_code, target_code) not in supported_pairs:
        return (
            False,
            "",
            f"Apertium does not support {source_code} -> {target_code}.",
        )

    src_iso = APP_TO_APERTIUM_CODE[source_code]
    tgt_iso = APP_TO_APERTIUM_CODE[target_code]

    try:
        response = requests.get(
            APERTIUM_TRANSLATE_URL,
            params={"q": text, "langpair": f"{src_iso}|{tgt_iso}"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        return False, "", "Apertium fallback request timed out."
    except requests.exceptions.ConnectionError:
        return False, "", "Unable to connect to Apertium fallback service."
    except requests.exceptions.RequestException as exc:
        return False, "", f"Apertium network error: {exc}"

    if response.status_code != 200:
        return False, "", f"Apertium returned HTTP status {response.status_code}."

    try:
        payload = response.json()
    except (ValueError, json.JSONDecodeError):
        return False, "", "Apertium returned an invalid JSON response."

    if not isinstance(payload, dict):
        return False, "", "Apertium returned an unexpected response format."

    if payload.get("responseStatus") != 200:
        detail = str(payload.get("responseDetails") or payload.get("explanation") or "").strip()
        return False, "", f"Apertium error: {detail or 'Translation failed.'}"

    response_data = payload.get("responseData")
    if not isinstance(response_data, dict):
        return False, "", "Apertium response is missing translation data."

    translated = response_data.get("translatedText")
    if not isinstance(translated, str) or not translated.strip():
        return False, "", "Apertium returned an empty translation."

    return True, html.unescape(translated.strip()), "Translated using Apertium fallback."


def translate_text(text: str, source_code: str, target_code: str) -> Tuple[bool, str, str, str]:
    """Orchestrate translation using MyMemory with Apertium fallback.

    Returns:
        Tuple of (success, translated_text_or_empty, detail_message, service_status).
    """
    cleaned_text = text.strip()
    if not cleaned_text:
        return False, "", "Please enter some text to translate.", "Translation unavailable."

    if source_code == target_code:
        return False, "", "Source and target languages must be different.", "Translation unavailable."

    byte_count = get_utf8_byte_length(cleaned_text)
    if byte_count > MAX_INPUT_BYTES:
        return (
            False,
            "",
            f"Input exceeds the {MAX_INPUT_BYTES}-byte limit ({byte_count} bytes). "
            "Please shorten your text.",
            "Translation unavailable.",
        )

    offline_hit = lookup_offline_greeting(cleaned_text, source_code, target_code)
    if offline_hit is not None:
        return True, offline_hit, "Translated using built-in dictionary.", "Translated using built-in dictionary."

    mm_ok, mm_text, mm_msg = translate_with_mymemory(cleaned_text, source_code, target_code)
    if mm_ok and is_suspicious_translation(cleaned_text, mm_text, source_code, target_code):
        mm_ok = False
        mm_msg = "MyMemory returned an invalid or untranslated response."

    if mm_ok:
        # Check if MyMemory returned unchanged text for distinct languages
        if mm_text.strip().casefold() == cleaned_text.casefold():
            ap_ok, ap_text, _ = translate_with_apertium(cleaned_text, source_code, target_code)
            if (
                ap_ok
                and not is_suspicious_translation(cleaned_text, ap_text, source_code, target_code)
                and ap_text.strip().casefold() != cleaned_text.casefold()
                and not ap_text.startswith("*")
            ):
                return True, ap_text, "Translated using Apertium fallback.", "Translated using Apertium fallback."
        return True, mm_text, "Translated using MyMemory.", "Translated using MyMemory."

    # MyMemory failed -> attempt Apertium fallback if supported
    ap_ok, ap_text, ap_msg = translate_with_apertium(cleaned_text, source_code, target_code)
    if ap_ok and is_suspicious_translation(cleaned_text, ap_text, source_code, target_code):
        ap_ok = False
        ap_msg = "Apertium returned an invalid or untranslated response."

    if ap_ok:
        return True, ap_text, "Translated using Apertium fallback.", "Translated using Apertium fallback."

    return (
        False,
        "",
        f"Translation unavailable. {mm_msg} Fallback: {ap_msg}",
        "Translation unavailable.",
    )


def render_copy_button(text_to_copy: str) -> None:
    """Render a styled client-side Copy Translation button using HTML/JS."""
    safe_json_text = json.dumps(text_to_copy)
    component_html = f"""
    <div style="display:flex; align-items:center; width:100%;">
      <button id="copy-btn" onclick="copyTranslatedText()" style="
          width: 100%;
          padding: 0.52rem 0.9rem;
          border-radius: 0.6rem;
          border: 1px solid rgba(99, 102, 241, 0.45);
          background: rgba(30, 41, 59, 0.9);
          color: #e2e8f0;
          font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
          font-size: 0.9rem;
          font-weight: 600;
          cursor: pointer;
          transition: all 0.2s ease;
      ">Copy Translation</button>
    </div>
    <script>
      function copyTranslatedText() {{
        const text = {safe_json_text};
        const btn = document.getElementById("copy-btn");
        if (!text) return;

        const onSuccess = () => {{
          btn.innerText = "Copied!";
          btn.style.borderColor = "#10b981";
          btn.style.color = "#6ee7b7";
          setTimeout(() => {{
            btn.innerText = "Copy Translation";
            btn.style.borderColor = "rgba(99, 102, 241, 0.45)";
            btn.style.color = "#e2e8f0";
          }}, 2000);
        }};

        if (navigator.clipboard && window.isSecureContext) {{
          navigator.clipboard.writeText(text).then(onSuccess).catch(() => fallbackCopy(text, onSuccess));
        }} else {{
          fallbackCopy(text, onSuccess);
        }}
      }}

      function fallbackCopy(text, onSuccess) {{
        const textarea = document.createElement("textarea");
        textarea.value = text;
        textarea.style.position = "fixed";
        textarea.style.left = "-9999px";
        document.body.appendChild(textarea);
        textarea.select();
        try {{
          document.execCommand("copy");
          onSuccess();
        }} catch (err) {{}}
        document.body.removeChild(textarea);
      }}
    </script>
    """
    components.html(component_html, height=46)


def init_session_state() -> None:
    """Initialize Streamlit session state defaults."""
    if "source_lang" not in st.session_state:
        st.session_state.source_lang = "English (en)"
    if "target_lang" not in st.session_state:
        st.session_state.target_lang = "Hindi (hi)"
    if "input_text" not in st.session_state:
        st.session_state.input_text = ""
    if "translated_text" not in st.session_state:
        st.session_state.translated_text = ""
    if "status_type" not in st.session_state:
        st.session_state.status_type = None
    if "status_message" not in st.session_state:
        st.session_state.status_message = ""
    if "service_status" not in st.session_state:
        st.session_state.service_status = ""


def swap_languages() -> None:
    """Swap source and target languages, and move existing translation to input."""
    old_source = st.session_state.source_lang
    st.session_state.source_lang = st.session_state.target_lang
    st.session_state.target_lang = old_source

    if st.session_state.translated_text.strip():
        st.session_state.input_text = st.session_state.translated_text
        st.session_state.translated_text = ""

    st.session_state.status_type = None
    st.session_state.status_message = ""
    st.session_state.service_status = ""


def clear_all() -> None:
    """Clear input text, translated output, and status messages."""
    st.session_state.input_text = ""
    st.session_state.translated_text = ""
    st.session_state.status_type = None
    st.session_state.status_message = ""
    st.session_state.service_status = ""


def inject_custom_css() -> None:
    """Inject modern dark-theme styling for the Streamlit app."""
    st.markdown(
        """
        <style>
        .stApp {
            background: radial-gradient(circle at top right, #172554 0%, #0b0f19 45%, #070a12 100%);
            color: #e2e8f0;
        }
        .block-container {
            max-width: 1080px;
            padding-top: 2.2rem;
            padding-bottom: 2.5rem;
        }
        .hero-card {
            background: rgba(17, 24, 39, 0.78);
            border: 1px solid rgba(99, 102, 241, 0.25);
            border-radius: 1rem;
            padding: 1.5rem 1.75rem;
            margin-bottom: 1.4rem;
            box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
        }
        .hero-title {
            font-size: 2rem;
            font-weight: 700;
            margin: 0;
            background: linear-gradient(90deg, #f8fafc, #93c5fd, #a5b4fc);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .hero-subtitle {
            color: #94a3b8;
            font-size: 0.98rem;
            margin-top: 0.45rem;
            margin-bottom: 0;
        }
        .section-card {
            background: rgba(15, 23, 42, 0.72);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 0.9rem;
            padding: 1.15rem 1.25rem;
            margin-bottom: 1rem;
        }
        .byte-counter {
            font-size: 0.82rem;
            color: #94a3b8;
            margin-top: 0.25rem;
        }
        .byte-counter.over-limit {
            color: #f87171;
            font-weight: 600;
        }
        div[data-testid="stTextArea"] textarea {
            background-color: #0f172a !important;
            color: #f1f5f9 !important;
            border: 1px solid rgba(148, 163, 184, 0.24) !important;
            border-radius: 0.7rem !important;
            font-size: 1rem !important;
            line-height: 1.55 !important;
        }
        div[data-testid="stTextArea"] textarea:focus {
            border-color: #6366f1 !important;
            box-shadow: 0 0 0 1px #6366f1 !important;
        }
        div.stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #4f46e5, #06b6d4);
            color: #ffffff;
            border: none;
            border-radius: 0.65rem;
            font-weight: 600;
            padding: 0.6rem 1.2rem;
            transition: transform 0.15s ease, opacity 0.15s ease;
        }
        div.stButton > button[kind="primary"]:hover {
            opacity: 0.94;
            transform: translateY(-1px);
        }
        div.stButton > button[kind="secondary"],
        div[data-testid="stDownloadButton"] > button {
            background-color: rgba(30, 41, 59, 0.9);
            color: #e2e8f0;
            border: 1px solid rgba(148, 163, 184, 0.3);
            border-radius: 0.6rem;
            font-weight: 600;
        }
        .footer-note {
            text-align: center;
            color: #64748b;
            font-size: 0.82rem;
            margin-top: 1.5rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    """Run the Streamlit Language Translation Tool."""
    st.set_page_config(
        page_title="Language Translation Tool",
        page_icon="🌐",
        layout="wide",
    )

    init_session_state()
    inject_custom_css()

    st.markdown(
        """
        <div class="hero-card">
            <h1 class="hero-title">🌐 Language Translation Tool</h1>
            <p class="hero-subtitle">
                Translate seamlessly across 21 Indian and international languages using MyMemory with Apertium fallback.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Language selection row
    with st.container():
        st.markdown('<div class="section-card">', unsafe_allow_html=True)
        lang_col1, swap_col, lang_col2 = st.columns([5, 1.4, 5], vertical_alignment="bottom")

        with lang_col1:
            st.selectbox(
                "Source Language",
                options=LANGUAGE_OPTIONS,
                key="source_lang",
            )

        with swap_col:
            st.button(
                "⇄ Swap",
                on_click=swap_languages,
                use_container_width=True,
                help="Swap source and target languages",
            )

        with lang_col2:
            st.selectbox(
                "Target Language",
                options=LANGUAGE_OPTIONS,
                key="target_lang",
            )
        st.markdown("</div>", unsafe_allow_html=True)

    # Input and Output text areas side by side
    io_col1, io_col2 = st.columns(2, gap="large")

    with io_col1:
        st.subheader("Source Text")
        st.text_area(
            "Enter text to translate",
            key="input_text",
            height=220,
            placeholder="Type or paste text here (maximum 500 UTF-8 bytes per request)...",
            label_visibility="collapsed",
        )
        byte_len = get_utf8_byte_length(st.session_state.input_text)
        counter_class = "byte-counter over-limit" if byte_len > MAX_INPUT_BYTES else "byte-counter"
        st.markdown(
            f'<div class="{counter_class}">{byte_len} / {MAX_INPUT_BYTES} UTF-8 bytes</div>',
            unsafe_allow_html=True,
        )

        action_col1, action_col2 = st.columns([2, 1])
        with action_col1:
            translate_clicked = st.button(
                "Translate",
                type="primary",
                use_container_width=True,
            )
        with action_col2:
            st.button(
                "Clear Text",
                on_click=clear_all,
                use_container_width=True,
            )

    if translate_clicked:
        src_code = LANGUAGES[st.session_state.source_lang]
        tgt_code = LANGUAGES[st.session_state.target_lang]
        with st.spinner("Translating..."):
            success, result_text, message, service_status = translate_text(
                st.session_state.input_text,
                src_code,
                tgt_code,
            )
        st.session_state.service_status = service_status
        if success:
            st.session_state.translated_text = result_text
            st.session_state.status_type = "success"
            st.session_state.status_message = message
        else:
            st.session_state.translated_text = ""
            st.session_state.status_type = "error"
            st.session_state.status_message = message

    with io_col2:
        st.subheader("Translated Text")
        st.text_area(
            "Translation output",
            value=st.session_state.translated_text,
            height=220,
            placeholder="Your translation will appear here...",
            disabled=True,
            label_visibility="collapsed",
        )
        st.markdown('<div class="byte-counter">&nbsp;</div>', unsafe_allow_html=True)

        out_col1, out_col2 = st.columns(2)
        has_output = bool(st.session_state.translated_text.strip())
        src_code = LANGUAGES[st.session_state.source_lang]
        tgt_code = LANGUAGES[st.session_state.target_lang]

        with out_col1:
            if has_output:
                render_copy_button(st.session_state.translated_text)
            else:
                st.button("Copy Translation", disabled=True, use_container_width=True)

        with out_col2:
            st.download_button(
                label="Download Translation",
                data=st.session_state.translated_text,
                file_name=f"translation_{src_code}_to_{tgt_code}.txt",
                mime="text/plain",
                disabled=not has_output,
                use_container_width=True,
            )

    # Status feedback banner
    if st.session_state.status_type == "success" and st.session_state.status_message:
        st.success(st.session_state.service_status or st.session_state.status_message)
    elif st.session_state.status_type == "error" and st.session_state.status_message:
        st.error(st.session_state.status_message)

    st.markdown(
        '<div class="footer-note">CodeAlpha Artificial Intelligence Internship • Common greetings use a built-in dictionary; other text uses MyMemory &amp; Apertium APIs</div>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
