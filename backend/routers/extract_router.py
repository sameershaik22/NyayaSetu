from fastapi import APIRouter
from pydantic import BaseModel
import re
from typing import List, Optional, Dict, Any
from datetime import datetime

router = APIRouter()

class ExtractRequest(BaseModel):
    full_text: str
    filename: Optional[str] = "unknown.pdf"


# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────────────────────────────────────

ACTOR_VOCABULARY = [
    "petitioner", "respondent", "appellant", "defendant", "plaintiff",
    "state", "union of india", "central government", "state government",
    "department", "authority", "commissioner", "collector",
    "secretary", "cpio", "registrar", "district magistrate", "district collector",
    "tribunal", "municipality", "municipal corporation", "corporation",
    "board", "ministry", "government", "officer", "superintendent",
    "inspector", "director", "controller", "chairman", "executive",
]

MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december"
)

# ─────────────────────────────────────────────────────────────────────────────
# UTILITY: SENTENCE SPLITTER
# ─────────────────────────────────────────────────────────────────────────────

def split_sentences(text: str) -> List[str]:
    sentences = re.split(r'(?<=[.!?])\s+', text)
    return [s.strip() for s in sentences if len(s.strip()) > 20]


# ─────────────────────────────────────────────────────────────────────────────
# STAGE 1: SECTION CLASSIFIER
# ─────────────────────────────────────────────────────────────────────────────

def classify_sentence(sentence: str) -> str:
    """Classify a sentence into its judgment section role."""
    s = sentence.lower()

    if any(kw in s for kw in [
        "petition is dismissed", "appeal is dismissed", "writ petition is dismissed",
        "petition is allowed", "appeal is allowed", "writ petition is allowed",
        "is hereby quashed", "stands dismissed", "stands allowed", "is set aside",
        "is disposed of", "is accordingly dismissed", "is accordingly allowed",
    ]):
        return "decision"

    if any(kw in s for kw in [
        "the court observed", "it is noted that", "we are of the view",
        "in our opinion", "we find that", "having considered", "in our view",
        "we are satisfied", "it is well settled", "it is settled law",
        "this court holds", "we hold that", "it is clear that",
    ]):
        return "reasoning"

    if any(kw in s for kw in [
        "learned counsel submitted", "it is submitted by", "petitioner contends",
        "respondent contends", "counsel argued", "it is argued", "it is contended",
        "it was submitted", "counsel for the",
    ]):
        return "argument"

    if any(kw in s for kw in [
        "brief background", "the petitioner filed", "facts arising from",
        "this petition arises", "this appeal arises", "brief facts",
        "by way of background", "the matter pertains",
    ]):
        return "background"

    if any(kw in s for kw in [
        "is directed to", "are directed to", "is hereby directed",
        "shall provide", "shall submit", "shall pay", "shall comply",
        "shall file", "shall produce", "shall furnish", "shall deposit",
        "shall implement", "shall take", "shall ensure", "shall issue",
        "must comply", "is ordered to", "are ordered to",
        "shall not", "must not", "is restrained", "is prohibited",
    ]):
        return "direction_candidate"

    return "general"


# ─────────────────────────────────────────────────────────────────────────────
# STAGE 2: OPERATIVE DIRECTION TEST
# ─────────────────────────────────────────────────────────────────────────────

def is_operative_direction(sentence: str) -> bool:
    """
    True only if the sentence is a genuine operative court order.
    Excludes negated duties, quoted/reported speech, conditional framing.
    """
    s = sentence.lower()
    s_stripped = s.strip()

    # Reject: prohibitory (handled separately)
    if re.search(r'\bshall\s+not\b', s):
        return False
    if re.search(r'\b(need not|not required to|no obligation to|not necessary to)\b', s):
        return False

    # Reject: quoted/reported — "observed that … shall"
    if re.search(r'\b(observed|submitted|argued|contended|stated|noted)\s+that\b', s):
        return False

    # Reject: conditional framing
    if re.search(r'\b(if|in case|should|could|would|may)\b.*\bshall\b', s):
        return False

    # Reject: starts with party attribution
    if re.match(r'^(the petitioner|the appellant|the respondent claims|it is submitted|according to|as per)', s_stripped):
        return False

    # Must have enforcement verb
    if any(kw in s for kw in [
        "is directed to", "are directed to", "is hereby directed",
        "shall provide", "shall submit", "shall pay", "shall comply",
        "shall file", "shall produce", "shall furnish", "shall deposit",
        "shall implement", "shall take", "shall ensure", "shall issue",
        "must comply", "is ordered to", "are ordered to",
    ]):
        return True

    return False


def is_prohibitory_direction(sentence: str) -> bool:
    """Detects mandatory restrictions."""
    s = sentence.lower()
    return bool(re.search(
        r'\b(shall not|must not|is restrained from|is prohibited from|is injuncted|no coercive action|shall refrain)\b',
        s
    ))


# ─────────────────────────────────────────────────────────────────────────────
# LANGUAGE STRENGTH
# ─────────────────────────────────────────────────────────────────────────────

def classify_language_strength(sentence: str) -> str:
    s = sentence.lower()
    if re.search(r'\b(shall not|must not|is restrained|is prohibited|is injuncted|shall refrain)\b', s):
        return "prohibitory"
    if re.search(r'\b(is directed to|are directed to|is hereby directed|shall|must|is ordered to)\b', s):
        return "mandatory"
    if re.search(r'\b(may consider|it would be appropriate|is recommended|should consider)\b', s):
        return "advisory"
    if re.search(r'\b(may|can|is entitled to|is at liberty)\b', s):
        return "permissive"
    return "advisory"


# ─────────────────────────────────────────────────────────────────────────────
# ACTOR EXTRACTION
# ─────────────────────────────────────────────────────────────────────────────

def extract_actor(sentence: str) -> str:
    """Extract WHO must act. Returns 'Not specified' — never infers."""
    s_lower = sentence.lower()

    enforcement_pattern = r'(.{0,60}?)\s+(?:is directed to|are directed to|is hereby directed|is ordered to|are ordered to|shall\s)'
    match = re.search(enforcement_pattern, s_lower)
    if match:
        candidate = re.sub(r'^(the|a|an)\s+', '', match.group(1).strip())
        for actor in ACTOR_VOCABULARY:
            if actor in candidate:
                idx = s_lower.find(actor)
                return sentence[idx: idx + len(actor)].title()

    for actor in ACTOR_VOCABULARY:
        if re.search(r'\b' + re.escape(actor) + r'\b', s_lower):
            idx = s_lower.find(actor)
            return sentence[idx: idx + len(actor)].title()

    return "Not specified"


# ─────────────────────────────────────────────────────────────────────────────
# ACTION VERB + OBJECT
# ─────────────────────────────────────────────────────────────────────────────

def extract_action_components(sentence: str):
    s_lower = sentence.lower()
    action_verbs = [
        "submit", "provide", "pay", "file", "produce", "furnish", "deposit",
        "implement", "take", "ensure", "issue", "comply", "report", "appear",
        "intimate", "return", "release", "supply", "give", "send", "forward",
    ]
    for verb in action_verbs:
        pattern = rf'\b{verb}\b\s+(.{{3,80}?})(?:\s+within|\s+by|\s+before|\.|\,|$)'
        match = re.search(pattern, s_lower)
        if match:
            return verb, match.group(1).strip().rstrip('.,')[:80]

    to_match = re.search(r'\bto\s+(\w+)\s+(.{3,60}?)(?:\s+within|\s+by|\.|\,|$)', s_lower)
    if to_match:
        return to_match.group(1), to_match.group(2).strip()[:80]

    return "comply with order", "Not specified"


# ─────────────────────────────────────────────────────────────────────────────
# RECIPIENT
# ─────────────────────────────────────────────────────────────────────────────

def extract_recipient(sentence: str) -> str:
    s_lower = sentence.lower()
    patterns = [
        r'submit\w*\s+(?:to|before)\s+(?:this\s+)?(.{3,50}?)(?:\s+within|\.|,|$)',
        r'(?:to|before)\s+(?:this\s+)?(court|tribunal|registry|authority|committee|commission)',
        r'report\s+to\s+(.{3,50}?)(?:\s+within|\.|,|$)',
    ]
    for pat in patterns:
        m = re.search(pat, s_lower)
        if m:
            return m.group(1).strip().title()[:60]
    return "Not specified"


# ─────────────────────────────────────────────────────────────────────────────
# SOURCE LOCATION
# ─────────────────────────────────────────────────────────────────────────────

def find_source_location(text: str, sentence: str) -> Dict[str, Any]:
    idx = text.lower().find(sentence.lower()[:60])
    if idx == -1:
        return {"page": "Unknown", "paragraph": "Unknown",
                "text": sentence, "location_label": "Location unknown"}

    text_before = text[:idx]
    page_matches = re.findall(r'(?:Page|Pg\.?)\s*(\d+)', text_before, re.IGNORECASE)
    para_matches = re.findall(r'(?:Para(?:graph)?|[^a-z])\s*(\d+)', text_before, re.IGNORECASE)

    page = page_matches[-1] if page_matches else str(max(1, idx // 1500 + 1))
    para = para_matches[-1] if para_matches else str(max(1, idx // 300 + 1))

    return {
        "page": page,
        "paragraph": para,
        "text": sentence[:300],
        "location_label": f"Page {page} \u2192 Paragraph {para}"
    }


# ─────────────────────────────────────────────────────────────────────────────
# DEADLINE INTELLIGENCE
# ─────────────────────────────────────────────────────────────────────────────

def extract_deadline_intelligence(sentence: str) -> Dict[str, Any]:
    """Detect and classify deadline. Never calculates calendar dates for relative."""
    s_lower = sentence.lower()

    # 1. Specific calendar date
    date_pat = (
        r'(?:on\s+or\s+before\s+|by\s+|before\s+)'
        r'(\d{1,2}(?:st|nd|rd|th)?\s+(?:' + '|'.join(MONTHS) + r')\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})'
    )
    dm = re.search(date_pat, s_lower)
    if dm:
        return {
            "raw": dm.group(0).strip(),
            "type": "specific_date",
            "normalized": dm.group(1).strip(),
            "anchor": "specific_date",
            "resolvable": True
        }

    # 2. Relative from order
    om = re.search(
        r'within\s+(\d+|one|two|three|four|five|six|seven|eight|ten|fifteen|thirty|sixty|ninety)\s+'
        r'(day|week|month|fortnight)s?\s+(?:from|of)\s+(?:the\s+)?(?:date\s+of\s+)?(?:this\s+)?order',
        s_lower
    )
    if om:
        return {
            "raw": om.group(0).strip(),
            "type": "relative_duration",
            "normalized": f"{om.group(1)} {om.group(2)}s from order date",
            "anchor": "order_date",
            "resolvable": False
        }

    # 3. Relative from receipt/service
    rm = re.search(
        r'within\s+(\d+|one|two|three|four|five|six|seven|eight|ten|fifteen|thirty|sixty|ninety)\s+'
        r'(day|week|month|fortnight)s?\s+(?:from|of)\s+(?:receipt|service|communication)',
        s_lower
    )
    if rm:
        return {
            "raw": rm.group(0).strip(),
            "type": "relative_event",
            "normalized": f"{rm.group(1)} {rm.group(2)}s from receipt of order",
            "anchor": "receipt_of_order",
            "resolvable": False
        }

    # 4. Generic within X
    gm = re.search(
        r'within\s+(\d+|one|two|three|four|five|six|seven|eight|ten|fifteen|thirty|sixty|ninety)\s+'
        r'(day|week|month|fortnight)s?',
        s_lower
    )
    if gm:
        return {
            "raw": gm.group(0).strip(),
            "type": "relative_duration",
            "normalized": f"{gm.group(1)} {gm.group(2)}s from order date",
            "anchor": "order_date",
            "resolvable": False
        }

    return {
        "raw": "Not specified",
        "type": "unspecified",
        "normalized": "Not specified in judgment",
        "anchor": None,
        "resolvable": False
    }


# ─────────────────────────────────────────────────────────────────────────────
# WHY REQUIRED — BUILT FROM STRUCTURED FIELDS
# ─────────────────────────────────────────────────────────────────────────────

def build_why_required(actor: str, action_verb: str, action_object: str,
                       source_location: Dict, language_strength: str) -> str:
    location_label = source_location.get("location_label", "the judgment")
    verb_map = {
        "mandatory": "explicitly directed",
        "prohibitory": "explicitly restricted",
        "advisory": "recommended",
        "permissive": "permitted"
    }
    verb = verb_map.get(language_strength, "directed")
    actor_display = actor if actor != "Not specified" else "the responsible party"
    obj_display = action_object if action_object != "Not specified" else "the required action"
    return (
        f"The court {verb} {actor_display} to {action_verb} {obj_display}. "
        f"Source: {location_label}. Language: {language_strength.upper()}."
    )


# ─────────────────────────────────────────────────────────────────────────────
# STRUCTURED JUDGMENT PARSING
# ─────────────────────────────────────────────────────────────────────────────

def parse_judgment_structure(text: str) -> Dict[str, Any]:
    sentences = split_sentences(text)

    sections: Dict[str, List[str]] = {
        "background": [], "arguments": [], "reasoning": [],
        "decision": [], "operative_directions": [],
        "prohibitory_directions": [], "general": [],
    }

    full_directions: List[Dict[str, Any]] = []

    for sentence in sentences:
        label = classify_sentence(sentence)

        if label == "direction_candidate":
            if is_prohibitory_direction(sentence):
                sections["prohibitory_directions"].append(sentence)
                source = find_source_location(text, sentence)
                full_directions.append({
                    "text": sentence,
                    "classification": "direction",
                    "language_strength": "prohibitory",
                    "actor": extract_actor(sentence),
                    "action_verb": "refrain from",
                    "action_object": "prohibited action",
                    "recipient": "Not specified",
                    "deadline": {
                        "raw": "Not specified", "type": "unspecified",
                        "normalized": "Not specified in judgment",
                        "anchor": None, "resolvable": False
                    },
                    "source": source,
                    "why_required": f"The court issued a mandatory restriction. Source: {source.get('location_label', 'judgment')}.",
                    "creates_task": False,
                    "verification_status": "pending",
                })
            elif is_operative_direction(sentence):
                sections["operative_directions"].append(sentence)
                actor = extract_actor(sentence)
                action_verb, action_object = extract_action_components(sentence)
                recipient = extract_recipient(sentence)
                deadline = extract_deadline_intelligence(sentence)
                strength = classify_language_strength(sentence)
                source = find_source_location(text, sentence)
                why = build_why_required(actor, action_verb, action_object, source, strength)

                full_directions.append({
                    "text": sentence,
                    "classification": "direction",
                    "language_strength": strength,
                    "actor": actor,
                    "action_verb": action_verb,
                    "action_object": action_object,
                    "recipient": recipient,
                    "deadline": deadline,
                    "source": source,
                    "why_required": why,
                    "creates_task": True,
                    "verification_status": "pending",
                })
        elif label in sections:
            sections[label].append(sentence)
        else:
            sections["general"].append(sentence)

    return {
        "sections": sections,
        "full_directions": full_directions,
        "operative_section": "\n".join(sections["operative_directions"]),
        "has_actionable_directions": any(d["creates_task"] for d in full_directions),
    }


# ─────────────────────────────────────────────────────────────────────────────
# LEGACY EXTRACTORS
# ─────────────────────────────────────────────────────────────────────────────

def extract_case_title(text: str) -> str:
    patterns = [
        r'(?:WRIT PETITION|W\.P\.|CRL\.|CIVIL APPEAL|CRIMINAL APPEAL|SLP)[\s\S]{0,30}(?:NO|\.)\s*[\d/]+\s*(?:OF|of)\s*\d{4}',
        r'(?:IN THE MATTER OF|BETWEEN):\s*\n\s*([^\n]+)',
        r'(?:Petitioner|Appellant)[\s\S]{0,5}\n([^\n]+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            title = match.group(0).strip()
            if len(title) > 10:
                return title[:120]
    case_num = re.search(r'(?:W\.?P\.?|CRL|SLP|CA)[\s\.]*(?:NO\.?\s*)?(\d+\s*/\s*\d{4})', text, re.IGNORECASE)
    if case_num:
        return f"Case No. {case_num.group(1)}"
    return ""


def extract_date(text: str) -> str:
    patterns = [
        r'Date\s*of\s*Order[:\s]+(\d{1,2}(?:st|nd|rd|th)?\s+\w+\s+\d{4})',
        r'Dated[:\s]+(\d{1,2}(?:st|nd|rd|th)?\s+\w+\s+\d{4})',
        r'(\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})',
        r'(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
        r'Date[:\s]+(\d{4}-\d{2}-\d{2})',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return ""


def extract_parties(text: str) -> str:
    petitioner, respondent = "", ""
    pet_patterns = [
        r'([^\n]+)\s+\.{3,}\s*Petitioner',
        r'([^\n]+)\s+\.{3,}\s*Appellant',
        r'Petitioner[:\s]+([^\n]+)',
    ]
    resp_patterns = [
        r'([^\n]+)\s+\.{3,}\s*Respondent',
        r'Respondent[:\s]+([^\n]+)',
        r'vs?\.?\s*\n\s*([^\n]+)',
    ]
    for p in pet_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            petitioner = m.group(1).strip()[:80]
            break
    for p in resp_patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            respondent = m.group(1).strip()[:80]
            break
    if petitioner and respondent:
        return f"Petitioner: {petitioner} | Respondent: {respondent}"
    elif petitioner:
        return f"Petitioner: {petitioner}"
    elif respondent:
        return f"Respondent: {respondent}"
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# MAIN API ENDPOINT
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/extract-data")
async def extract_data(request: ExtractRequest):
    text = request.full_text

    case_title = extract_case_title(text)
    date = extract_date(text)
    parties = extract_parties(text)
    structure = parse_judgment_structure(text)

    full_directions = structure["full_directions"]
    operative_only = [d for d in full_directions if d["creates_task"]]

    # Confidence
    fields_found = sum(1 for f in [case_title, date, parties] if f)
    direction_bonus = min(20, len(operative_only) * 8)
    confidence = min(100, 40 + (fields_found * 10) + direction_bonus)
    if len(text) < 500:
        confidence -= 20
    confidence = max(30, min(95, confidence))

    # Legacy fields for backward-compat
    first_source_text = ""
    if operative_only:
        src = operative_only[0]["source"]
        first_source_text = src.get("location_label", "") + \
                            " \u2192 \"" + operative_only[0]["text"][:200] + "\""

    timeline_parts = [
        d["deadline"]["normalized"]
        for d in operative_only
        if d["deadline"]["type"] != "unspecified"
    ]
    timeline = " | ".join(timeline_parts[:3]) if timeline_parts else "As per court directions"
    directions_list = [d["text"] for d in operative_only] or ["No administrative action required"]

    if not case_title and not operative_only:
        return {
            "error": "Manual review required",
            "confidence": 30,
            "case_title": "Court Judgment \u2013 Title Not Extracted",
            "date": "Date not specified",
            "parties": "Parties not clearly identified",
            "directions": ["No administrative action required"],
            "full_directions": [],
            "timeline": "As per court directions",
            "source_text": text[:300] if text else "",
            "structured_data": {},
            "filename": request.filename,
        }

    return {
        "case_title": case_title or "Court Judgment \u2013 Title Not Extracted",
        "date": date or "Date not specified",
        "parties": parties or "Parties not clearly identified",
        "directions": directions_list,
        "full_directions": full_directions,
        "operative_count": len(operative_only),
        "has_actionable_directions": structure["has_actionable_directions"],
        "timeline": timeline,
        "source_text": first_source_text or text[:300],
        "structured_data": {
            "operative_section": structure["operative_section"],
            "decision_sentences": structure["sections"]["decision"],
            "reasoning_count": len(structure["sections"]["reasoning"]),
            "prohibitory_count": len(structure["sections"]["prohibitory_directions"]),
        },
        "confidence": confidence,
        "filename": request.filename,
    }