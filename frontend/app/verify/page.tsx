"use client";
import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { verifyRecord } from "@/lib/api";

// ─── Types ────────────────────────────────────────────────────────────────────
interface CaseData {
  case_title: string; date: string; parties: string;
  directions: string[]; timeline: string; confidence: number;
  source_text?: string; pdf_url?: string; // pdf_url if available
}
interface ActionPlan {
  type: string; action: string; department: string;
  deadline: string; priority: string; confidence: number;
  justification?: string; source_text?: string;
  sub_actions?: { step: number; task: string; responsible: string; status: string }[];
  legal_basis?: string;
  // Phase 1
  why_required?: string;
  source_location?: string;
  language_strength?: string;
  actor?: string;
  deadline_raw?: string;
}
interface Summary {
  case_summary: string;
  court_directions: string[];
  case_type: "compliance" | "appeal" | "informational";
  summary_confidence: number;
}

// ─── Config ──────────────────────────────────────────────────────────────────
const PRIORITY_BADGE: Record<string, string> = {
  High: "badge-high", Medium: "badge-medium", Low: "badge-low",
};
const CASE_TYPE_META = {
  compliance: { label: "Compliance Required", badge: "bg-blue-100 text-blue-800 border-blue-200", icon: "✔" },
  appeal: { label: "Consider Appeal", badge: "bg-yellow-100 text-yellow-800 border-yellow-200", icon: "⚖" },
  informational: { label: "Informational Only", badge: "bg-gray-100 text-gray-600 border-gray-200", icon: "ℹ" },
};
const CONFIDENCE_LABEL = (n: number) =>
  n >= 80 ? "High confidence — LLM generated strong outputs"
    : n >= 50 ? "Medium confidence — some directives inferred"
      : "Low confidence — manual verification strongly recommended";
const CONFIDENCE_COLOR = (n: number) =>
  n >= 80 ? "text-green-700" : n >= 50 ? "text-yellow-700" : "text-red-700";
const CONFIDENCE_STROKE = (n: number) =>
  n >= 80 ? "#16a34a" : n >= 50 ? "#d97706" : "#dc2626";

const LANGUAGE_BADGE: Record<string, { label: string; color: string; dot: string }> = {
  mandatory:   { label: "MANDATORY",   color: "bg-red-100 text-red-800 border-red-200",      dot: "🔴" },
  prohibitory: { label: "PROHIBITORY", color: "bg-orange-100 text-orange-800 border-orange-200", dot: "🟠" },
  advisory:    { label: "ADVISORY",    color: "bg-yellow-100 text-yellow-800 border-yellow-200", dot: "🟡" },
  permissive:  { label: "PERMISSIVE",  color: "bg-gray-100 text-gray-600 border-gray-200",    dot: "⚪" },
  informational: { label: "NO ACTION",   color: "bg-gray-100 text-gray-500 border-gray-200",    dot: "⚪" },
};

// ─── Component ────────────────────────────────────────────────────────────────
export default function VerifyPage() {
  const router = useRouter();
  const [caseData, setCaseData] = useState<CaseData | null>(null);
  const [actionPlan, setActionPlan] = useState<ActionPlan | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [editedCase, setEditedCase] = useState<CaseData | null>(null);
  const [editedPlan, setEditedPlan] = useState<ActionPlan | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [reviewerNotes, setReviewerNotes] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ status: string; message: string } | null>(null);
  const [whyOpen, setWhyOpen] = useState(false);

  useEffect(() => {
    const cd = sessionStorage.getItem("nyaya_case_data");
    const ap = sessionStorage.getItem("nyaya_action_plan");
    const sm = sessionStorage.getItem("nyaya_summary");
    setTimeout(() => {
      if (cd) { const p = JSON.parse(cd); setCaseData(p); setEditedCase(p); }
      if (ap) { const p = JSON.parse(ap); setActionPlan(p); setEditedPlan(p); }
      if (sm) { setSummary(JSON.parse(sm)); }
    }, 0);
  }, []);

  const handleVerify = async (status: "approved" | "rejected" | "edited") => {
    if (!caseData || !actionPlan) return;
    setLoading(true);
    try {
      const res = await verifyRecord({
        case_data: (status === "edited" ? editedCase! : caseData) as unknown as Record<string, unknown>,
        action_plan: (status === "edited" ? editedPlan! : actionPlan) as unknown as Record<string, unknown>,
        status,
        reviewer_notes: reviewerNotes,
      });
      setResult({ status, message: res.message });
      sessionStorage.removeItem("nyaya_case_data");
      sessionStorage.removeItem("nyaya_action_plan");
      sessionStorage.removeItem("nyaya_summary");
    } catch (e) {
      setResult({ status: "error", message: `Error: ${e instanceof Error ? e.message : "Unknown"}` });
    } finally {
      setLoading(false);
    }
  };

  const ctMeta = summary ? CASE_TYPE_META[summary.case_type] : null;
  const noActions = summary?.court_directions[0] === "No direct compliance required.";

  if (!caseData || !actionPlan) {
    return (
      <div className="max-w-xl mx-auto px-6 py-16 text-center">
        <div className="glass-card p-10 animate-fade-in">
          <div className="text-4xl mb-4">📋</div>
          <h2 className="text-lg font-bold text-gray-900 mb-2">No Case Data Found</h2>
          <p className="text-gray-500 text-sm mb-6">Upload and process a court document first.</p>
          <button className="btn-primary" onClick={() => router.push("/")}>← Back to Upload</button>
        </div>
      </div>
    );
  }

  if (result) {
    const ok = result.status === "approved" || result.status === "edited";
    return (
      <div className="max-w-xl mx-auto px-6 py-16 text-center">
        <div className={`glass-card p-10 animate-fade-in border-t-4 ${ok ? "border-green-500" : result.status === "rejected" ? "border-red-500" : "border-yellow-500"}`}>
          <div className="text-5xl mb-4">{ok ? "✅" : result.status === "rejected" ? "❌" : "⚠"}</div>
          <h2 className="text-lg font-bold text-gray-900 mb-2">
            {ok ? "Record Approved & Saved to Dashboard" : result.status === "rejected" ? "Record Rejected" : "Error"}
          </h2>
          <p className="text-gray-500 text-sm mb-6">{result.message}</p>
          <div className="flex gap-3 justify-center">
            <button className="btn-primary btn-ghost" onClick={() => router.push("/")}>+ New Document</button>
            {ok && <button className="btn-primary btn-success" onClick={() => router.push("/dashboard")}>View Dashboard →</button>}
          </div>
        </div>
      </div>
    );
  }

  const sourceText = actionPlan.source_text || caseData.source_text;
  const confidence = actionPlan.confidence;
  const circumference = 2 * Math.PI * 44;

  return (
    <div className="max-w-7xl mx-auto px-4 py-6">
      {/* ── Top Banner ─────────────────────────────────────────────────────── */}
      <div className="mb-5 p-3 rounded border border-yellow-300 bg-yellow-50 text-yellow-800 text-xs font-semibold flex items-center gap-2">
        <span className="text-base">⚠</span>
        <span>
          <strong>AI Suggested Output — Requires Human Verification.</strong>{" "}
          All fields are AI-generated. Review carefully before approving. Approved records are saved to the dashboard.
        </span>
      </div>

      {/* Breadcrumb */}
      <div className="flex items-center gap-2 text-xs text-gray-400 mb-4 flex-wrap justify-between">
        <div>
          <button onClick={() => router.push("/")} className="hover:text-gray-700">Upload</button>
          <span className="mx-2">/</span>
          <span className="font-semibold text-blue-800">Split-Screen Verification</span>
        </div>
        <button
          onClick={() => setIsEditing(!isEditing)}
          className={`text-xs px-4 py-1.5 rounded-full border font-medium transition-colors shadow-sm ${isEditing ? "bg-blue-100 text-blue-800 border-blue-300" : "bg-white text-gray-700 border-gray-300 hover:bg-gray-50"
            }`}
        >
          {isEditing ? "✎ Edit Mode: ON" : "✎ Enable Editing"}
        </button>
      </div>

      {/* SPLIT SCREEN GRID */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-200px)]">

        {/* ══════════════════════════════════════
             LEFT COLUMN: SOURCE & SUMMARY
            ══════════════════════════════════════ */}
        <div className="flex flex-col gap-4 overflow-y-auto pr-2 pb-10">
          
          <div className="glass-card border-t-4 border-gray-800 h-full flex flex-col">
             <div className="p-4 border-b border-gray-100 bg-gray-50 flex items-center justify-between">
                <h2 className="text-sm font-bold text-gray-800 flex items-center gap-2">
                    <span className="text-xl">📄</span> Document Context & Extract
                </h2>
             </div>
             <div className="p-5 flex-1 overflow-y-auto space-y-6">
                
                {/* Summary */}
                {summary && (
                  <div>
                    <h3 className="section-label mb-2 text-blue-800 border-b pb-1">LLM Case Summary</h3>
                    <div className="text-sm text-gray-700 leading-relaxed space-y-2 p-3 bg-blue-50/50 rounded border border-blue-100">
                      {summary.case_summary.split('. ').filter(Boolean).map((s, i) => (
                        <p key={i}>{s.endsWith('.') ? s : s + '.'}</p>
                      ))}
                    </div>
                  </div>
                )}

                {/* Metadata */}
                <div>
                   <h3 className="section-label mb-3 border-b pb-1">Extracted Metadata</h3>
                   <div className="grid grid-cols-1 gap-3">
                     {[
                       { label: "Case Title", key: "case_title", icon: "📌" },
                       { label: "Date of Order", key: "date", icon: "📅" },
                       { label: "Parties Involved", key: "parties", icon: "👥" },
                       { label: "Timeline", key: "timeline", icon: "⏱" },
                     ].map(({ label, key, icon }) => (
                       <div key={key}>
                         <div className="text-xs font-semibold text-gray-500 mb-1">{icon} {label}</div>
                         {isEditing ? (
                           <input
                             className="input-dark w-full"
                             value={editedCase?.[key as keyof CaseData] as string || ""}
                             onChange={(e) => setEditedCase((p) => p ? { ...p, [key]: e.target.value } : p)}
                           />
                         ) : (
                           <div className="text-sm text-gray-800 bg-gray-50 border border-gray-100 rounded px-3 py-2">
                             {caseData[key as keyof CaseData] as string || "—"}
                           </div>
                         )}
                       </div>
                     ))}
                   </div>
                </div>

                {/* Directions */}
                <div>
                   <h3 className="section-label mb-3 border-b pb-1">Identified Directives</h3>
                   {(isEditing ? editedCase?.directions : caseData.directions)?.map((d, i) => (
                     <div key={i} className="flex gap-2 mb-2 p-2 bg-gray-50 rounded border border-gray-100">
                       <span className="font-bold text-gray-400 text-sm shrink-0">{i + 1}.</span>
                       {isEditing ? (
                         <textarea className="input-dark text-sm w-full min-h-[60px]" value={d}
                           onChange={(e) => {
                             const nd = [...(editedCase?.directions || [])];
                             nd[i] = e.target.value;
                             setEditedCase((p) => p ? { ...p, directions: nd } : p);
                           }} />
                       ) : (
                         <span className="text-sm text-gray-800 leading-relaxed">{d}</span>
                       )}
                     </div>
                   ))}
                </div>

             </div>
          </div>
        </div>

        {/* ══════════════════════════════════════
             RIGHT COLUMN: AI PLAN & APPROVAL
            ══════════════════════════════════════ */}
        <div className="flex flex-col gap-4 overflow-y-auto pr-2 pb-10">

          {/* AI Action Plan */}
          <div className="glass-card border-t-4 border-blue-600 flex-shrink-0">
             <div className="p-4 border-b border-gray-100 bg-blue-50 flex items-center justify-between">
                <h2 className="text-sm font-bold text-blue-900 flex items-center gap-2">
                    <span className="text-xl">🎯</span> Generated Action Plan
                </h2>
                {actionPlan.type && (
                  <span className={`text-xs px-3 py-1 rounded-full font-bold shadow-sm ${actionPlan.type === "Compliance"
                      ? "bg-blue-600 text-white"
                      : actionPlan.type.toLowerCase().includes("appeal")
                        ? "bg-yellow-500 text-white"
                        : "bg-gray-500 text-white"
                    }`}>
                    {actionPlan.type}
                  </span>
                )}
             </div>
             
             <div className="p-5 space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  {[
                    { label: "Department", key: "department", icon: "🏛" },
                    { label: "Deadline", key: "deadline", icon: "📅" },
                  ].map(({ label, key, icon }) => (
                    <div key={key}>
                      <div className="text-xs font-semibold text-gray-500 mb-1">{icon} {label}</div>
                      {isEditing ? (
                        <input className="input-dark text-sm w-full"
                          value={editedPlan?.[key as keyof ActionPlan] as string || ""}
                          onChange={(e) => setEditedPlan((p) => p ? { ...p, [key]: e.target.value } : p)} />
                      ) : (
                        <div className="text-sm font-medium text-gray-900 bg-gray-50 border border-gray-200 rounded px-3 py-2 shadow-sm">
                          {actionPlan[key as keyof ActionPlan] as string || "—"}
                        </div>
                      )}
                    </div>
                  ))}
                  
                  <div className="col-span-2 sm:col-span-1">
                      <div className="text-xs font-semibold text-gray-500 mb-1">🔺 Priority</div>
                      {isEditing ? (
                        <select className="input-dark text-sm w-full"
                          value={editedPlan?.priority || "Medium"}
                          onChange={(e) => setEditedPlan((p) => p ? { ...p, priority: e.target.value } : p)}>
                          <option>High</option><option>Medium</option><option>Low</option>
                        </select>
                      ) : (
                        <div className="text-sm text-gray-900 bg-gray-50 border border-gray-200 rounded px-3 py-2 shadow-sm">
                          <span className={PRIORITY_BADGE[actionPlan.priority] || PRIORITY_BADGE.Medium}>{actionPlan.priority} Priority</span>
                        </div>
                      )}
                  </div>
                </div>

                <div>
                  <div className="text-xs font-semibold text-gray-500 mb-1">✅ Primary Action Task</div>
                  {isEditing ? (
                    <textarea className="input-dark text-sm w-full min-h-[72px]"
                      value={editedPlan?.action || ""}
                      onChange={(e) => setEditedPlan((p) => p ? { ...p, action: e.target.value } : p)} />
                  ) : (
                    <div className="text-sm font-medium text-blue-900 bg-blue-50 border border-blue-200 rounded p-4 shadow-inner">
                      {actionPlan.action}
                    </div>
                  )}
                </div>

                {/* WHO / WHAT / WHEN / TO WHOM */}
              {(actionPlan.actor || actionPlan.deadline_raw) && (
                <div className="mt-3 grid grid-cols-2 gap-3">
                  {[
                    { label: "WHO", value: actionPlan.actor || "Not specified", icon: "👤" },
                    { label: "WHAT", value: `${actionPlan.action}`, icon: "✅" },
                    { label: "WHEN", value: actionPlan.deadline_raw || actionPlan.deadline || "Not specified", icon: "📅" },
                    { label: "SOURCE", value: actionPlan.source_location || "See judgment", icon: "📍" },
                  ].map(({ label, value, icon }) => (
                    <div key={label} className="p-2.5 rounded border border-gray-100 bg-gray-50">
                      <div className="text-xs font-bold text-gray-400 mb-1">{icon} {label}</div>
                      <div className="text-xs text-gray-800 font-medium leading-snug">{value}</div>
                    </div>
                  ))}
                </div>
              )}

              {/* WHY IS THIS ACTION REQUIRED — expandable */}
              {(actionPlan.why_required || actionPlan.source_location) && (
                <div className="mt-3 rounded border border-indigo-200 overflow-hidden">
                  <button
                    className="w-full flex items-center justify-between px-3 py-2 bg-indigo-50 hover:bg-indigo-100 transition-colors text-left"
                    onClick={() => setWhyOpen(!whyOpen)}
                  >
                    <span className="text-xs font-bold text-indigo-800">🔍 Why is this action required?</span>
                    <span className="text-indigo-500 text-xs">{whyOpen ? "▲" : "▼"}</span>
                  </button>
                  {whyOpen && (
                    <div className="p-3 space-y-2 bg-white">
                      {actionPlan.why_required && (
                        <p className="text-xs text-gray-700 leading-relaxed">{actionPlan.why_required}</p>
                      )}
                      {actionPlan.source_location && (
                        <div className="flex items-center gap-2 text-xs text-indigo-700 font-medium">
                          <span>📍</span>
                          <span>{actionPlan.source_location}</span>
                        </div>
                      )}
                      {actionPlan.language_strength && (() => {
                        const lb = LANGUAGE_BADGE[actionPlan.language_strength!] || LANGUAGE_BADGE.mandatory;
                        return (
                          <span className={`inline-flex items-center gap-1 text-xs font-bold px-2 py-0.5 rounded border ${lb.color}`}>
                            {lb.dot} {lb.label}
                          </span>
                        );
                      })()}
                    </div>
                  )}
                </div>
              )}

              {actionPlan.justification && (
                  <div className="mt-4 p-3 rounded-lg border border-indigo-100 bg-indigo-50/50 flex gap-3">
                    <span className="text-xl">🧠</span>
                    <div>
                        <span className="text-xs font-bold text-indigo-900 block mb-1">Explainable AI Reasoning</span>
                        <p className="text-xs text-indigo-800 leading-relaxed">{actionPlan.justification}</p>
                    </div>
                  </div>
                )}
             </div>
          </div>
          
          {/* Reviewer & Controls */}
          <div className="flex gap-4">
              <div className="glass-card p-4 flex-1">
                <div className="text-xs font-semibold text-gray-500 mb-2">📝 Officer Notes</div>
                <textarea className="input-dark text-sm min-h-[110px] w-full"
                  placeholder="Add manual remarks, exceptions, or specific instructions..."
                  value={reviewerNotes}
                  onChange={(e) => setReviewerNotes(e.target.value)} />
              </div>

              <div className="glass-card p-4 w-48 flex flex-col justify-center items-center shrink-0">
                <div className="text-xs font-semibold text-gray-500 mb-3 text-center">Verification</div>
                <div className="w-full space-y-3">
                  <button
                    className="btn-primary btn-success w-full justify-center shadow-md py-3"
                    onClick={() => handleVerify(isEditing ? "edited" : "approved")}
                    disabled={loading}
                  >
                    {loading ? <span className="spinner" /> : "✓"} {isEditing ? "Save & Approve" : "Approve"}
                  </button>
                  <button
                    className="btn-primary btn-danger w-full justify-center py-2 bg-red-50 hover:bg-red-100 text-red-600 border border-red-200"
                    onClick={() => handleVerify("rejected")}
                    disabled={loading}
                  >
                    Reject
                  </button>
                </div>
              </div>
          </div>

        </div>
      </div>
    </div>
  );
}
