"use client";

import { useState } from "react";
import { Flag, X } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface CorrectionModalProps {
  entityType: "researcher" | "institution" | "publication";
  entityId: string;
  entityName: string;
}

export function CorrectionModal({
  entityType,
  entityId,
  entityName,
}: CorrectionModalProps) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [relationship, setRelationship] = useState("researcher_self");
  const [requestType, setRequestType] = useState("factual_correction");
  const [description, setDescription] = useState("");
  const [evidenceUrl, setEvidenceUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await apiFetch<{ message: string }>("/corrections", {
        method: "POST",
        body: JSON.stringify({
          entity_type: entityType,
          entity_id: entityId,
          requester_name: name,
          requester_email: email,
          requester_relationship: relationship,
          request_type: requestType,
          description,
          evidence_url: evidenceUrl || null,
        }),
      });
      setFeedback({ ok: true, msg: res.message });
      setDescription("");
      setEvidenceUrl("");
    } catch (err) {
      setFeedback({
        ok: false,
        msg: err instanceof Error ? err.message : "Submission failed",
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <button
        type="button"
        id={`btn-report-correction-${entityType}`}
        onClick={() => setOpen(true)}
        className="brd-btn-secondary text-xs"
      >
        <Flag className="h-3.5 w-3.5" />
        Submit Correction / Privacy Request
      </button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ backgroundColor: "rgba(0, 0, 0, 0.55)" }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="correction-dialog-title"
        >
          <div className="brd-card w-full max-w-lg p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 id="correction-dialog-title" className="font-serif text-xl font-bold">
                  Submit Record Correction
                </h2>
                <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                  Record: {entityName}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="brd-btn-secondary !p-1.5"
                aria-label="Close modal"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="mt-4 space-y-3.5 text-sm">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold mb-1">Your Name *</label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="brd-input"
                    placeholder="Dr. A. Rahman"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Contact Email *</label>
                  <input
                    required
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="brd-input"
                    placeholder="name@institution.ac.bd"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold mb-1">Relationship</label>
                  <select
                    value={relationship}
                    onChange={(e) => setRelationship(e.target.value)}
                    className="brd-select"
                  >
                    <option value="researcher_self">Profile Subject (Self)</option>
                    <option value="institution_representative">Institution Representative</option>
                    <option value="coauthor">Co-author / Colleague</option>
                    <option value="public">Public Reader</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1">Request Type</label>
                  <select
                    value={requestType}
                    onChange={(e) => setRequestType(e.target.value)}
                    className="brd-select"
                  >
                    <option value="factual_correction">Factual Metadata Correction</option>
                    <option value="affiliation_change">Employment / Affiliation Update</option>
                    <option value="duplicate_report">Report Duplicate Profile</option>
                    <option value="privacy_redaction">Privacy / Contact Redaction</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold mb-1">
                  Details of Correction *
                </label>
                <textarea
                  required
                  minLength={10}
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="brd-textarea"
                  placeholder="Describe the inaccurate or outdated field and the accurate information..."
                />
              </div>

              <div>
                <label className="block text-xs font-semibold mb-1">
                  Official Evidence URL (Staff Directory / ORCID / DOI)
                </label>
                <input
                  type="url"
                  value={evidenceUrl}
                  onChange={(e) => setEvidenceUrl(e.target.value)}
                  className="brd-input"
                  placeholder="https://..."
                />
              </div>

              {feedback && (
                <div
                  className={`p-3 rounded-md text-xs ${
                    feedback.ok ? "brd-badge-verified" : "brd-badge-disputed"
                  }`}
                >
                  {feedback.msg}
                </div>
              )}

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="brd-btn-secondary"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="brd-btn-primary"
                >
                  {submitting ? "Submitting..." : "Submit for Review"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
