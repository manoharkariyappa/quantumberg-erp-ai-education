
import requests
import frappe


PROVIDER_URLS = {
    "OpenAI": "https://api.openai.com/v1",
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Groq": "https://api.groq.com/openai/v1",
}


def get_api_key(doc):
    return doc.get_password("api_key")


@frappe.whitelist()
def test_provider(name):
    """Test the API connection for an AI Provider Settings record."""

    if frappe.session.user == "Guest":
        frappe.throw("Please log in first.")

    doc = frappe.get_doc("AI Provider Settings", name)

    if not doc.has_permission("read"):
        frappe.throw("You do not have permission to access this provider.")

    if not doc.enabled:
        frappe.throw("Enable this provider before testing.")

    api_key = get_api_key(doc)

    if not api_key:
        frappe.throw("Please configure the API key.")

    provider = doc.provider_name

    try:
        if provider in ("OpenAI", "OpenRouter", "Groq"):
            base_url = (
                doc.api_base_url or PROVIDER_URLS[provider]
            ).rstrip("/")

            response = requests.get(
                f"{base_url}/models",
                headers={
                    "Authorization": f"Bearer {api_key}"
                },
                timeout=30,
            )

        elif provider == "Google AI Studio":
            response = requests.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={
                    "x-goog-api-key": api_key
                },
                timeout=30,
            )

        elif provider == "OpenCode Agent":
            frappe.throw(
                "OpenCode Agent will be configured in the separate "
                "OpenCode integration step."
            )

        else:
            frappe.throw("Unsupported AI provider.")

        if response.ok:
            return {
                "success": True,
                "provider": provider,
                "message": "Connection successful.",
            }

        error_details = (response.text or "No response body")[:1500]

        frappe.throw(
            f"Connection failed. HTTP status: {response.status_code}\n"
            f"Provider response: {error_details}"
        )

    except requests.RequestException:
        frappe.throw(
            "Could not connect to the provider. Check your network "
            "and provider configuration."
        )
