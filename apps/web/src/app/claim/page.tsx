"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { CheckCircle2, Search, Sparkles, UserPlus } from "lucide-react";
import { apiFetch } from "@/lib/api";

function ClaimPortalInner() {
  const sp = useSearchParams();
  const preselectedId = sp.get("researcher_id") || "";
  const preselectedName = sp.get("name") || "";

  // Step 1: Search existing profiles before registration (Section 13)
  const [searchQuery, setSearchQuery] = useState(preselectedName);
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [searching, setSearching] = useState(false);

  // Selected mode: claim existing vs submit new
  const [selectedResearcherId, setSelectedResearcherId] = useState<string>(preselectedId);
  const [isNewRegistration, setIsNewRegistration] = useState<boolean>(!preselectedId);

  // Reference lists
  const [institutions, setInstitutions] = useState<any[]>([]);
  const [categories, setCategories] = useState<any[]>([]);

  // Form state
  const [claimantName, setClaimantName] = useState(preselectedName);
  const [institutionalEmail, setInstitutionalEmail] = useState("");
  const [orcidId, setOrcidId] = useState("");
  const [orcidPreview, setOrcidPreview] = useState<any | null>(null);
  const [orcidLoading, setOrcidLoading] = useState(false);
  const [institutionId, setInstitutionId] = useState("");
  const [departmentName, setDepartmentName] = useState("");
  const [designation, setDesignation] = useState("");
  const [categorySlug, setCategorySlug] = useState("assistant-professor");
  const [interests, setInterests] = useState("");
  const [biography, setBiography] = useState("");
  const [evidenceUrl, setEvidenceUrl] = useState("");

  // Email verification flow
  const [submittedClaim, setSubmittedClaim] = useState<{
    claim_id: string;
    verification_token_preview: string;
    message: string;
  } | null>(null);
  const [tokenInput, setTokenInput] = useState("");
  const [emailVerifiedMsg, setEmailVerifiedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    apiFetch<{ items: any[] }>("/institutions?page_size=100")
      .then((r) => setInstitutions(r.items || []))
      .catch(() => {});
    apiFetch<{ items: any[] }>("/categories")
      .then((r) => setCategories(r.items || []))
      .catch(() => {});
  }, []);

  const handleProfileLookup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    setSearching(true);
    try {
      const res = await apiFetch<{ items: any[] }>(
        `/researchers?q=${encodeURIComponent(searchQuery.trim())}&page_size=6`
      );
      setSearchResults(res.items || []);
    } catch {
      setSearchResults([]);
    } finally {
      setSearching(false);
    }
  };

  const handleOrcidLookup = async () => {
    if (!orcidId.trim()) return;
    setOrcidLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ record: any }>(
        `/orcid-preview/${encodeURIComponent(orcidId.trim())}`
      );
      const rec = res.record;
      setOrcidPreview(rec);
      if (rec.full_name && !claimantName) setClaimantName(rec.full_name);
      if (rec.biography && !biography) setBiography(rec.biography);
      if (rec.keywords?.length && !interests) setInterests(rec.keywords.join(", "));
      if (rec.employments?.length && !designation) {
        setDesignation(rec.employments[0].designation || "");
        setDepartmentName(rec.employments[0].department || "");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "ORCID lookup failed");
    } finally {
      setOrcidLoading(false);
    }
  };

  const handleSubmitClaim = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await apiFetch<{
        claim_id: string;
        verification_token_preview: string;
        message: string;
      }>("/profile-claims", {
        method: "POST",
        body: JSON.stringify({
          researcher_id: isNewRegistration ? null : selectedResearcherId || null,
          is_new_registration: isNewRegistration,
          claimant_name: claimantName,
          institutional_email: institutionalEmail,
          orcid_id: orcidId || null,
          institution_id: institutionId || null,
          department_name: departmentName || null,
          designation: designation || null,
          category_slug: categorySlug || null,
          research_interests: interests
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          biography: biography || null,
          supporting_evidence_url: evidenceUrl || null,
        }),
      });
      setSubmittedClaim(res);
      setTokenInput(res.verification_token_preview);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit claim");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyEmailToken = async () => {
    if (!submittedClaim) return;
    try {
      const res = await apiFetch<{ message: string }>(
        `/profile-claims/${submittedClaim.claim_id}/verify-email`,
        {
          method: "POST",
          body: JSON.stringify({ verification_token: tokenInput }),
        }
      );
      setEmailVerifiedMsg(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    }
  };

  return (
    <div className="brd-container py-8 md:py-10 max-w-4xl space-y-8">
      <div>
        <h1 className="text-3xl font-bold">
          Researcher Self-Registration &amp; Profile Claim Portal
        </h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-secondary)" }}>
          Search the directory before registering to prevent duplicate profiles. Connect your ORCID iD and verify your institutional email address for editorial approval.
        </p>
      </div>

      {/* Step 1: Search Existing Profiles Before Registration */}
      <section className="brd-card p-6 space-y-4">
        <h2 className="text-lg font-bold">Step 1: Check Existing Directory Records</h2>
        <form onSubmit={handleProfileLookup} className="flex gap-2">
          <div className="relative flex-1">
            <Search
              className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--text-muted)" }}
            />
            <input
              id="claim-search-existing"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search your name or ORCID iD first..."
              className="brd-input !pl-9"
            />
          </div>
          <button type="submit" className="brd-btn-secondary">
            {searching ? "Searching..." : "Search"}
          </button>
        </form>

        {searchResults.length > 0 && (
          <div className="space-y-2">
            <div className="text-xs font-semibold" style={{ color: "var(--text-muted)" }}>
              Matching profiles found — click &ldquo;Claim This Profile&rdquo; if one is yours:
            </div>
            {searchResults.map((r) => (
              <div
                key={r.id}
                className="p-3 rounded border flex flex-wrap items-center justify-between gap-2 text-sm"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <div>
                  <Link href={`/researchers/${r.slug}`} className="font-semibold hover:underline">
                    {r.full_name}
                  </Link>{" "}
                  <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                    — {r.current_designation} · {r.institution_name}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedResearcherId(r.id);
                    setIsNewRegistration(false);
                    setClaimantName(r.full_name);
                    setOrcidId(r.orcid || "");
                  }}
                  className="brd-btn-secondary !py-1 !px-3 text-xs"
                >
                  Claim This Profile
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="flex items-center gap-3 pt-1 text-xs">
          <button
            type="button"
            onClick={() => {
              setIsNewRegistration(true);
              setSelectedResearcherId("");
            }}
            className={isNewRegistration ? "brd-btn-primary !py-1.5" : "brd-btn-secondary !py-1.5"}
          >
            <UserPlus className="h-3.5 w-3.5" />
            Submit New Researcher Profile
          </button>
          {!isNewRegistration && selectedResearcherId && (
            <span className="brd-badge brd-badge-partial">
              Claiming existing profile ({selectedResearcherId.slice(0, 8)}…)
            </span>
          )}
        </div>
      </section>

      {/* Step 2: ORCID Connection + Institutional Details */}
      <section className="brd-card p-6">
        <h2 className="text-lg font-bold mb-4">
          Step 2: {isNewRegistration ? "Submit Professional Profile" : "Verify Ownership & Proposed Updates"}
        </h2>

        <form onSubmit={handleSubmitClaim} className="space-y-4 text-sm">
          {/* Live ORCID Connection */}
          <div
            className="p-4 rounded-md border space-y-2"
            style={{
              backgroundColor: "var(--bg-subtle)",
              borderColor: "var(--border-subtle)",
            }}
          >
            <label className="block text-xs font-semibold">
              Connect ORCID iD (Auto-imports employment, degrees &amp; works from ORCID v3.0)
            </label>
            <div className="flex flex-col sm:flex-row gap-2">
              <input
                id="claim-orcid-input"
                value={orcidId}
                onChange={(e) => setOrcidId(e.target.value)}
                placeholder="0000-0002-XXXX-XXXX"
                className="brd-input font-mono"
              />
              <button
                type="button"
                onClick={handleOrcidLookup}
                disabled={orcidLoading}
                className="brd-btn-secondary shrink-0"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {orcidLoading ? "Fetching ORCID..." : "Import from ORCID"}
              </button>
            </div>
            {orcidPreview && (
              <p className="text-xs" style={{ color: "var(--accent-primary)" }}>
                Connected ORCID record for <strong>{orcidPreview.full_name}</strong> ({orcidPreview.works?.length || 0} works, {orcidPreview.educations?.length || 0} qualifications found).
              </p>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold mb-1">Full Name *</label>
              <input
                required
                value={claimantName}
                onChange={(e) => setClaimantName(e.target.value)}
                className="brd-input"
                placeholder="Prof. Dr. ..."
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">
                Official Institutional Email * (.ac.bd / .gov.bd / .org.bd / .edu)
              </label>
              <input
                required
                type="email"
                value={institutionalEmail}
                onChange={(e) => setInstitutionalEmail(e.target.value)}
                className="brd-input"
                placeholder="researcher@du.ac.bd"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold mb-1">Current Institution</label>
              <select
                value={institutionId}
                onChange={(e) => setInstitutionId(e.target.value)}
                className="brd-select"
              >
                <option value="">Select Registered Institution...</option>
                {institutions.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.official_name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">
                Department / Division / Laboratory
              </label>
              <input
                value={departmentName}
                onChange={(e) => setDepartmentName(e.target.value)}
                className="brd-input"
                placeholder="Department of Microbiology"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold mb-1">Current Designation</label>
              <input
                value={designation}
                onChange={(e) => setDesignation(e.target.value)}
                className="brd-input"
                placeholder="Associate Professor / Senior Scientific Officer"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold mb-1">
                Standardized Researcher Category
              </label>
              <select
                value={categorySlug}
                onChange={(e) => setCategorySlug(e.target.value)}
                className="brd-select"
              >
                {categories.map((c) => (
                  <option key={c.slug} value={c.slug}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1">
              Research Interests (comma-separated)
            </label>
            <input
              value={interests}
              onChange={(e) => setInterests(e.target.value)}
              className="brd-input"
              placeholder="Antimicrobial resistance, Probiotics, Pathogen genomics"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1">
              Professional Biography
            </label>
            <textarea
              rows={3}
              value={biography}
              onChange={(e) => setBiography(e.target.value)}
              className="brd-textarea"
              placeholder="Brief academic biography (do not include personal phone numbers or private home addresses)..."
            />
          </div>

          <div>
            <label className="block text-xs font-semibold mb-1">
              Official Institutional Staff Profile URL (Evidence for Verification)
            </label>
            <input
              type="url"
              value={evidenceUrl}
              onChange={(e) => setEvidenceUrl(e.target.value)}
              className="brd-input"
              placeholder="https://www.du.ac.bd/faculty/..."
            />
          </div>

          {error && <div className="p-3 rounded brd-badge-disputed text-xs">{error}</div>}

          <button
            type="submit"
            id="btn-submit-profile-claim"
            disabled={submitting}
            className="brd-btn-primary"
          >
            {submitting ? "Submitting..." : "Submit for Institutional Email & Admin Verification"}
          </button>
        </form>

        {/* Step 3: Institutional Email Token Verification */}
        {submittedClaim && (
          <div
            className="mt-6 p-4 rounded-md border space-y-3"
            style={{
              backgroundColor: "var(--status-verified-bg)",
              borderColor: "var(--status-verified-border)",
            }}
          >
            <div className="font-semibold text-sm flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4" />
              {submittedClaim.message}
            </div>
            {!emailVerifiedMsg ? (
              <div className="flex flex-col sm:flex-row gap-2 items-stretch sm:items-center">
                <input
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  className="brd-input font-mono text-xs"
                  placeholder="Enter institutional email verification token"
                />
                <button
                  type="button"
                  onClick={handleVerifyEmailToken}
                  className="brd-btn-primary shrink-0 text-xs"
                >
                  Confirm Institutional Email Token
                </button>
              </div>
            ) : (
              <div className="text-xs font-semibold">{emailVerifiedMsg}</div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

export default function ClaimPage() {
  return (
    <Suspense fallback={<div className="brd-container py-10 text-sm">Loading portal...</div>}>
      <ClaimPortalInner />
    </Suspense>
  );
}
