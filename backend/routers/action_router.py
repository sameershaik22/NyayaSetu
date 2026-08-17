from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional, Any, Dict
import json
from langchain_community.llms import Ollama
from langchain_core.prompts import PromptTemplate

router = APIRouter()

class ActionPlanRequest(BaseModel):
    case_title: str
    date: Optional[str] = ""
    parties: Optional[str] = ""
    directions: List[str] = []
    timeline: Optional[str] = ""
    confidence: Optional[int] = 70
    source_text: Optional[str] = ""
    case_type: Optional[str] = ""

try:
    llm = Ollama(model="llama3", temperature=0.1)
except Exception as e:
    llm = None
    print("Warning: Could not initialize Ollama LLM in action router.")

ACTION_PROMPT = PromptTemplate(
    input_variables=["directions", "parties", "case_title", "timeline"],
    template="""
    You are an expert administrative assistant for the government.
    Based on the following court directions, generate an action plan in valid JSON format.
    Do not use markdown blocks, output ONLY JSON.
    
    Inputs:
    Case Title: {case_title}
    Parties: {parties}
    Timeline Text: {timeline}
    Court Directions: {directions}
    
    Required JSON Fields:
    - "department": The specific government department responsible (e.g., "Ministry of Finance", "District Administration"). If unsure, use "Concerned Government Department".
    - "action": A single clear sentence describing the primary task.
    - "priority": "High", "Medium", or "Low" (High if there are penalties or tight deadlines).
    - "deadline": Format as YYYY-MM-DD. Infer from timeline text if possible, otherwise use "As per court order".
    - "justification": A short explanation of why you chose this action and priority.
    - "sub_actions": A list of short strings breaking down the tasks.
    
    Return ONLY valid JSON.
    """
)

@router.post("/generate-action-plan")
async def generate_action_plan(request: ActionPlanRequest):
    no_action = (
        not request.directions
        or request.directions == ["No administrative action required"]
        or (request.case_type or "").lower() in ("informational", "appeal outcome")
    )

    if no_action:
        return {
            "type": request.case_type or "Informational",
            "action": "No administrative action required",
            "department": "Not Applicable",
            "deadline": "Not Applicable",
            "priority": "Low",
            "confidence": 70,
            "justification": "No actionable directives found.",
            "source_text": request.source_text or "",
            "sub_actions": [],
            "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
        }

    if llm is None:
        # Fallback if LLM is down
        return {
            "type": "Compliance",
            "action": "LLM offline. Review manually.",
            "department": "Concerned Department",
            "deadline": "Manual Check Required",
            "priority": "Medium",
            "confidence": 0,
            "justification": "Fallback mode.",
            "source_text": request.source_text,
            "sub_actions": [],
            "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
        }

    try:
        chain = ACTION_PROMPT | llm
        result_str = chain.invoke({
            "directions": json.dumps(request.directions),
            "parties": request.parties,
            "case_title": request.case_title,
            "timeline": request.timeline
        })
        
        clean_str = result_str.replace("```json", "").replace("```", "").strip()
        result_data = json.loads(clean_str)
        
        sub_actions = []
        for i, sub in enumerate(result_data.get("sub_actions", [])):
            sub_actions.append({
                "step": i + 1,
                "task": str(sub),
                "responsible": result_data.get("department", "Concerned Department"),
                "status": "pending"
            })
            
        return {
            "type": request.case_type or "Compliance",
            "action": result_data.get("action", "Implement directives"),
            "department": result_data.get("department", "Concerned Department"),
            "deadline": result_data.get("deadline", "As per court order"),
            "priority": result_data.get("priority", "Medium"),
            "confidence": 85,
            "justification": result_data.get("justification", "Generated via LLM"),
            "source_text": request.source_text,
            "sub_actions": sub_actions,
            "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
        }

    except Exception as e:
        print(f"Action LLM parsing error: {e}")
        return {
            "type": "Compliance",
            "action": "Failed to generate plan via LLM",
            "department": "Review Manually",
            "deadline": "Review Manually",
            "priority": "High",
            "confidence": 0,
            "justification": f"Error: {str(e)}",
            "source_text": request.source_text,
            "sub_actions": [],
            "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
        }
