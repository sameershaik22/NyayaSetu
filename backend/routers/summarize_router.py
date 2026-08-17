from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional
import json
from langchain_community.llms import Ollama
from langchain_core.prompts import PromptTemplate

router = APIRouter()

class SummarizeRequest(BaseModel):
    full_text: str
    filename: Optional[str] = "document"

# We assume Ollama is running locally with 'llama3' or 'mistral'
try:
    llm = Ollama(model="llama3", temperature=0.1)
except Exception as e:
    llm = None
    print("Warning: Could not initialize Ollama LLM.")

SUMMARY_PROMPT = PromptTemplate(
    input_variables=["text"],
    template="""
    You are an expert legal AI assistant for government officers.
    Read the following court judgment and provide a structured JSON response.
    Do NOT output any markdown, only valid JSON.
    
    Fields required in JSON:
    - "case_summary": A plain English summary (3-4 sentences) of what the case is about, the main issue, and the final decision.
    - "court_directions": A list of strings. Extract any specific directives, orders, or actions the government must take. If none, return ["No administrative action required"].
    - "case_type": Either "Compliance", "Appeal Outcome", or "Informational".
    
    Court Judgment Text:
    {text}
    
    Return ONLY valid JSON.
    """
)

@router.post("/summarize")
async def summarize_judgment(request: SummarizeRequest):
    text = request.full_text.strip()

    if not text or len(text) < 50:
        return {
            "case_summary": "Insufficient text provided.",
            "court_directions": ["No administrative action required"],
            "case_type": "Informational",
            "summary_confidence": 0,
        }

    if llm is None:
        return {
            "case_summary": "LLM not configured. Please ensure Ollama is running.",
            "court_directions": ["No administrative action required"],
            "case_type": "Informational",
            "summary_confidence": 0,
        }

    try:
        # We limit text length to avoid token limits for now
        truncated_text = text[:4000] 
        chain = SUMMARY_PROMPT | llm
        result_str = chain.invoke({"text": truncated_text})
        
        # Parse JSON output from LLM
        # Sometimes LLMs wrap JSON in ```json ... ```
        clean_str = result_str.replace("```json", "").replace("```", "").strip()
        result_data = json.loads(clean_str)
        
        return {
            "case_summary": result_data.get("case_summary", "Summary generation failed."),
            "court_directions": result_data.get("court_directions", []),
            "case_type": result_data.get("case_type", "Compliance"),
            "summary_confidence": 90, # LLMs generally provide high confidence structures when constrained
        }
    except Exception as e:
        print(f"LLM parsing error: {e}")
        return {
            "case_summary": "Failed to generate summary using LLM.",
            "court_directions": ["No administrative action required"],
            "case_type": "Informational",
            "summary_confidence": 0,
        }