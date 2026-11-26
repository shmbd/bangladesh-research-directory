/**
 * Shared API client and domain formatting utilities for Bangladesh Research Directory.
 * Automatically resolves server-side vs browser base URLs.
 */

export const INSTITUTION_CATEGORY_LABELS: Record<string, string> = {
  public_university: "Public University",
  private_university: "Private University",
  agricultural_veterinary_university: "Agricultural & Veterinary University",
  medical_university_institution: "Medical University & Specialized Medical Institution",
  government_research_institute: "Government Research Institute",
  independent_research_organization: "Independent Research Organization",
  international_research_organization: "International Research Organization",
  specialized_scientific_technical: "Specialized Scientific & Technical Institution",
  university_research_centre: "University-Affiliated Research Centre",
};

export const BANGLADESH_DIVISIONS = [
  "Dhaka",
  "Chattogram",
  "Rajshahi",
  "Khulna",
  "Sylhet",
  "Barishal",
  "Rangpur",
  "Mymensingh",
];

export const VERIFICATION_LABELS: Record<
  string,
  { label: string; cssClass: string; description: string }
> = {
  verified: {
    label: "Verified",
    cssClass: "brd-badge brd-badge-verified",
    description:
      "Confirmed via official institutional staff directory, appointment record, or direct institutional confirmation.",
  },
  partially_verified: {
    label: "Partially Verified",
    cssClass: "brd-badge brd-badge-partial",
    description:
      "Identity or scholarly record verified via persistent registry (e.g. ORCID / ROR), awaiting direct institutional directory confirmation.",
  },
  unverified: {
    label: "Unverified",
    cssClass: "brd-badge brd-badge-unverified",
    description: "Record indexed from public metadata; editorial verification not yet completed.",
  },
  pending_review: {
    label: "Pending Review",
    cssClass: "brd-badge brd-badge-partial",
    description: "Queued for verification editor inspection.",
  },
  disputed: {
    label: "Disputed",
    cssClass: "brd-badge brd-badge-disputed",
    description: "Conflicting source evidence under administrative investigation.",
  },
  inactive: {
    label: "Inactive",
    cssClass: "brd-badge brd-badge-unverified",
    description: "Former or inactive research appointment.",
  },
  archived: {
    label: "Archived",
    cssClass: "brd-badge brd-badge-unverified",
    description: "Archived historical record.",
  },
};

export function getApiBase(): string {
  if (typeof window === "undefined") {
    return process.env.INTERNAL_API_BASE_URL || "http://127.0.0.1:8000/api/v1";
  }
  return process.env.NEXT_PUBLIC_API_BASE_URL || "/api/v1";
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const base = getApiBase();
  const url = `${base}${path.startsWith("/") ? path : `/${path}`}`;
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(url, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errJson = await res.json();
      detail = errJson.detail || errJson.message || detail;
    } catch {
      // ignore JSON parse failure
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

export function formatDateShort(iso?: string | null): string {
  if (!iso) return "Not yet verified";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Not yet verified";
  return d.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
