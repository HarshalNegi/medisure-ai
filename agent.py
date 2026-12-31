import os
import json
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

def explain_quote_with_gemini(applicant: dict, quote: dict) -> str:
    """
    Uses Gemini strictly to explain the deterministic pricing result,
    compliance guardrails, and mitigation steps. NEVER recalculates premiums.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return (
            "⚠️ **GEMINI_API_KEY not found in `.env`.** "
            "The deterministic pricing engine above worked fine! Add your API key to `.env` "
            "to enable live Gemini plain-English underwriting explanations."
        )

    client = genai.Client(api_key=api_key)

    system_prompt = """You are an expert Indian Health Insurance Underwriting Explainer Agent.
Your ONLY job is to explain the exact pricing output provided to you in clear, plain English for both a customer and an underwriter.
STRICT RULES:
1. NEVER recalculate or change any rupee number or decision.
2. Always highlight the Transaction Type (New / Renewal / SI Increase / Port) and why IRDAI rules applied.
3. If consent_required is true, clearly state that written disclosure and specific consent are needed.
4. If giving lifestyle mitigation tips (like quitting smoking), say 'may reduce your renewal loading — only if the filed product provides for removal of loadings when risk improves.'
5. Keep the explanation concise, structured, and jargon-free (3 short bullet sections: Decision & Price, Key Drivers & Guardrails, Next Steps)."""

    user_prompt = (
        f"Applicant Summary:\n{json.dumps(applicant, indent=2)}\n\n"
        f"Deterministic Engine Quote Result:\n{json.dumps(quote, indent=2)}"
    )

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
            ),
        )
        return response.text
    except Exception as e:
        return f"⚠️ Could not reach Gemini API: {e}"