
import requests
import frappe


PROVIDER_URLS = {
    "OpenAI": "https://api.openai.com/v1",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Groq": "https://api.groq.com/openai/v1",
}

GOOGLE_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


def _get_api_key(doc):
    return doc.get_password("api_key")


def _headers(provider, api_key):
    headers = {"Content-Type": "application/json"}

    if provider == "Google AI Studio":
        headers["x-goog-api-key"] = api_key
    else:
        headers["Authorization"] = f"Bearer {api_key}"

    if provider == "OpenRouter":
        headers["HTTP-Referer"] = frappe.utils.get_url()
        headers["X-Title"] = "Quantumberg AI Education"

    return headers


def _base_url(doc):
    return (
        doc.api_base_url
        or PROVIDER_URLS.get(doc.provider_name, "")
    ).rstrip("/")


def _get_provider_doc(name, require_enabled=True):
    if frappe.session.user == "Guest":
        frappe.throw("Please log in first.")

    doc = frappe.get_doc("AI Provider Settings", name)

    if not doc.has_permission("read"):
        frappe.throw("You do not have permission to access this provider.")

    if require_enabled and not doc.enabled:
        frappe.throw("Enable this provider before testing.")

    if not _get_api_key(doc):
        frappe.throw("Please configure the API key.")

    return doc


@frappe.whitelist()
def test_provider(name):
    """Test API key and provider connectivity."""

    doc = _get_provider_doc(name)
    provider = doc.provider_name
    api_key = _get_api_key(doc)

    try:
        if provider in ("OpenAI", "OpenRouter", "Groq"):
            base_url = _base_url(doc)

            if not base_url:
                frappe.throw("Provider API URL is not configured.")

            response = requests.get(
                f"{base_url}/models",
                headers=_headers(provider, api_key),
                timeout=30,
            )

        elif provider == "Google AI Studio":
            response = requests.get(
                f"{GOOGLE_API_BASE}/models",
                headers=_headers(provider, api_key),
                timeout=30,
            )

        elif provider == "OpenCode Agent":
            frappe.throw(
                "OpenCode Agent must be configured through the "
                "separate OpenCode integration."
            )

        else:
            frappe.throw("Unsupported AI provider.")

        if response.ok:
            return {
                "success": True,
                "provider": provider,
                "message": "API connection successful.",
            }

        details = (response.text or "No response body")[:1200]
        frappe.throw(
            f"Connection failed. HTTP {response.status_code}: {details}"
        )

    except requests.RequestException as exc:
        frappe.throw(
            f"Could not connect to {provider}. Check network and "
            f"provider configuration. Details: {str(exc)[:300]}"
        )


@frappe.whitelist()
def get_provider_models(name):
    """Return generation models available from this provider."""

    doc = _get_provider_doc(name, require_enabled=False)
    provider = doc.provider_name
    api_key = _get_api_key(doc)

    try:
        if provider == "Google AI Studio":
            response = requests.get(
                f"{GOOGLE_API_BASE}/models",
                headers=_headers(provider, api_key),
                timeout=30,
            )
        elif provider in ("OpenAI", "OpenRouter", "Groq"):
            base_url = _base_url(doc)
            if not base_url:
                frappe.throw("Provider API URL is not configured.")
            response = requests.get(
                f"{base_url}/models",
                headers=_headers(provider, api_key),
                timeout=30,
            )
        else:
            frappe.throw("This provider does not expose a model list.")

        if not response.ok:
            details = (response.text or "No response body")[:1200]
            frappe.throw(
                f"Could not retrieve models. HTTP {response.status_code}: {details}"
            )

        try:
            data = response.json()
        except ValueError:
            frappe.throw("The provider returned an invalid model list.")
    except requests.RequestException as exc:
        frappe.throw(
            f"Could not retrieve models from {provider}. "
            f"Check network and provider configuration. Details: {str(exc)[:300]}"
        )

    if provider == "Google AI Studio":
        records = data.get("models") if isinstance(data, dict) else None
        if not isinstance(records, list):
            frappe.throw("The provider returned an invalid model list.")
        models = [
            record["name"].removeprefix("models/")
            for record in records
            if isinstance(record, dict)
            and isinstance(record.get("name"), str)
            and record.get("name")
            and isinstance(record.get("supportedGenerationMethods"), list)
            and "generateContent" in record["supportedGenerationMethods"]
        ]
    else:
        records = data.get("data") if isinstance(data, dict) else None
        if not isinstance(records, list):
            frappe.throw("The provider returned an invalid model list.")
        models = [
            record["id"]
            for record in records
            if isinstance(record, dict)
            and isinstance(record.get("id"), str)
            and record.get("id")
        ]

    return {"models": sorted(set(models))}


@frappe.whitelist()
def test_provider_model(name):
    """
    Test text generation for the model configured in this record.

    This does not prove that the model supports vision or PDF input.
    """

    doc = _get_provider_doc(name)
    provider = doc.provider_name
    model = str(doc.model_name or "").strip()

    if not model:
        frappe.throw("Configure the Model Name before testing.")

    api_key = _get_api_key(doc)

    prompt = (
        'Return exactly this JSON object: '
        '{"status":"ok","provider_test":true}'
    )

    try:
        if provider == "Google AI Studio":
            response = requests.post(
                f"{GOOGLE_API_BASE}/models/{model}:generateContent",
                headers=_headers(provider, api_key),
                json={
                    "contents": [
                        {"role": "user", "parts": [{"text": prompt}]}
                    ],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "maxOutputTokens": 128,
                        "temperature": 0,
                    },
                },
                timeout=45,
            )
        elif provider in ("OpenAI", "OpenRouter", "Groq"):
            base_url = _base_url(doc)

            response = requests.post(
                f"{base_url}/chat/completions",
                headers=_headers(provider, api_key),
                json={
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": "Return valid JSON only.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "response_format": {"type": "json_object"},
                    "temperature": 0,
                    "max_tokens": 128,
                },
                timeout=45,
            )
        else:
            frappe.throw("Unsupported provider for model testing.")

        if not response.ok:
            details = (response.text or "No response body")[:1200]
            frappe.throw(
                f"Model test failed. HTTP {response.status_code}: {details}"
            )

        data = response.json()

        if provider == "Google AI Studio":
            parts = data.get("candidates", [{}])[0].get(
                "content", {}
            ).get("parts", [])
            content = "".join(
                part.get("text", "")
                for part in parts
                if isinstance(part, dict)
            )
        else:
            choices = data.get("choices") or []
            content = (
                choices[0].get("message", {}).get("content")
                if choices else None
            )
            finish_reason = (
                choices[0].get("finish_reason")
                if choices else None
            )

            if finish_reason == "length":
                frappe.throw(
                    "The model ran out of output tokens. "
                    "Try a model with a larger output-token limit."
                )

        if not isinstance(content, str) or not content.strip():
            frappe.throw("The model returned empty content.")

        return {
            "success": True,
            "provider": provider,
            "model": model,
            "message": "Text generation test successful.",
            "response": content[:500],
        }

    except requests.RequestException as exc:
        frappe.throw(
            f"Model request failed: {str(exc)[:300]}"
        )
