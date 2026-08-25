from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional, Any, Dict
import json
from langchain_community.llms import Ollama
from langchain_core.prompts import PromptTemplate

router = APIRouter()

class DeadlineObject(BaseModel):
    raw: Optional[str] = "Not specified"
    type: Optional[str] = "unspecified"
    normalized: Optional[str] = "Not specified in judgment"
    anchor: Optional[str] = None
    resolvable: Optional[bool] = False

class SourceObject(BaseModel):
    page: Optional[str] = "Unknown"
    paragraph: Optional[str] = "Unknown"
    text: Optional[str] = ""
    location_label: Optional[str] = ""

class FullDirection(BaseModel):
    text: str
    classification: Optional[str] = "direction"
    language_strength: Optional[str] = "mandatory"
    actor: Optional[str] = "Not specified"
    action_verb: Optional[str] = "comply with order"
    action_object: Optional[str] = "Not specified"
    recipient: Optional[str] = "Not specified"
    deadline: Optional[DeadlineObject] = None
    source: Optional[SourceObject] = None
    why_required: Optional[str] = ""
    creates_task: Optional[bool] = True

class ActionPlanRequest(BaseModel):
    case_title: str
    date: Optional[str] = ""
    parties: Optional[str] = ""
    directions: List[str] = []
    full_directions: Optional[List[Dict[str, Any]]] = []
    timeline: Optional[str] = ""
    confidence: Optional[int] = 70
    source_text: Optional[str] = ""
    case_type: Optional[str] = ""
    has_actionable_directions: Optional[bool] = None

try:
    llm = Ollama(model="llama3", temperature=0.1)
except Exception:
    llm = None
    print("Warning: Could not initialize Ollama LLM in action router.")

ACTION_PROMPT = PromptTemplate(
    input_variables=["directions", "parties", "case_title", "deadline_info", "actor_info"],
    template="""
    You are an expert administrative assistant for the government.
    Based on the following court directions, generate an action plan in valid JSON format.
    Do not use markdown blocks, output ONLY JSON.

    Case Title: {case_title}
    Parties: {parties}
    Primary Actor identified: {actor_info}
    Deadline (structured): {deadline_info}
    Court Directions: {directions}

    Required JSON Fields:
    - "department": The specific government department responsible. If genuinely unclear from the directions, use "Concerned Government Department". Do NOT invent one.
    - "action": A single clear sentence describing the primary task based on the directions.
    - "priority": "High", "Medium", or "Low". High if there are penalties or tight deadlines (under 30 days).
    - "justification": A short explanation of why you chose this department and priority.
    - "sub_actions": A list of short strings breaking down the tasks (max 5).

    IMPORTANT: For the deadline, you will be given a structured deadline object. Use the "normalized" value as-is.
    NEVER invent a calendar date if "resolvable" is false.

    Return ONLY valid JSON.
    """
)


def build_no_action_response(request: ActionPlanRequest) -> Dict[str, Any]:
    """Consistent response when no administrative action is required."""
    return {
        "type": request.case_type or "Informational",
        "action": "No administrative action required",
        "department": "Not Applicable",
        "deadline": "Not specified in judgment",
        "deadline_object": {
            "raw": "Not specified", "type": "unspecified",
            "normalized": "Not specified in judgment",
            "anchor": None, "resolvable": False
        },
        "priority": "Low",
        "confidence": 70,
        "justification": "This judgment does not contain operative directions requiring administrative action.",
        "source_text": request.source_text or "",
        "sub_actions": [],
        "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
        "why_required": "No administrative action required for this judgment.",
        "source_location": "",
        "language_strength": "informational",
        "actor": "Not Applicable",
        "creates_task": False,
    }


@router.post("/generate-action-plan")
async def generate_action_plan(request: ActionPlanRequest):
    # Determine if action is needed
    no_directions = (
        not request.directions
        or request.directions == ["No administrative action required"]
    )
    no_actionable = request.has_actionable_directions is False
    informational_type = (request.case_type or "").lower() in ("informational", "appeal outcome")

    if no_directions or no_actionable or (informational_type and no_directions):
        return build_no_action_response(request)

    # Pull structured data from the first operative direction if available
    primary_direction: Optional[Dict[str, Any]] = None
    if request.full_directions:
        operative = [d for d in request.full_directions if d.get("creates_task", True)]
        if operative:
            primary_direction = operative[0]

    # Extract structured fields
    if primary_direction:
        actor = primary_direction.get("actor", "Not specified")
        deadline_obj = primary_direction.get("deadline", {}) or {}
        why_required = primary_direction.get("why_required", "")
        source_obj = primary_direction.get("source", {}) or {}
        source_location = source_obj.get("location_label", "")
        language_strength = primary_direction.get("language_strength", "mandatory")
    else:
        actor = "Not specified"
        deadline_obj = {"raw": "Not specified", "type": "unspecified",
                        "normalized": "Not specified in judgment", "anchor": None, "resolvable": False}
        why_required = ""
        source_location = ""
        language_strength = "mandatory"

    deadline_normalized = deadline_obj.get("normalized", "Not specified in judgment")

    if llm is None:
        return {
            "type": request.case_type or "Compliance",
            "action": request.directions[0] if request.directions else "Review manually",
            "department": "Concerned Department",
            "deadline": deadline_normalized,
            "deadline_object": deadline_obj,
            "priority": "Medium",
            "confidence": 0,
            "justification": "LLM offline — rule-based extraction used.",
            "source_text": request.source_text,
            "sub_actions": [],
            "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
            "why_required": why_required,
            "source_location": source_location,
            "language_strength": language_strength,
            "actor": actor,
            "creates_task": True,
        }

    try:
        chain = ACTION_PROMPT | llm
        result_str = chain.invoke({
            "directions": json.dumps(request.directions),
            "parties": request.parties,
            "case_title": request.case_title,
            "deadline_info": json.dumps(deadline_obj),
            "actor_info": actor,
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
            "deadline": deadline_normalized,
            "deadline_object": deadline_obj,
            "priority": result_data.get("priority", "Medium"),
            "confidence": 85,
            "justification": result_data.get("justification", "Generated via LLM"),
            "source_text": request.source_text,
            "sub_actions": sub_actions,
            "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
            "why_required": why_required,
            "source_location": source_location,
            "language_strength": language_strength,
            "actor": actor,
            "creates_task": True,
        }

    except Exception as e:
        print(f"Action LLM parsing error: {e}")
        return {
            "type": request.case_type or "Compliance",
            "action": request.directions[0] if request.directions else "Review manually",
            "department": "Concerned Department",
            "deadline": deadline_normalized,
            "deadline_object": deadline_obj,
            "priority": "High",
            "confidence": 0,
            "justification": f"LLM error — rule-based extraction used. Error: {str(e)}",
            "source_text": request.source_text,
            "sub_actions": [],
            "legal_basis": f"Court Order dated {request.date}" if request.date else "As per judgment",
            "why_required": why_required,
            "source_location": source_location,
            "language_strength": language_strength,
            "actor": actor,
            "creates_task": True,
        }
