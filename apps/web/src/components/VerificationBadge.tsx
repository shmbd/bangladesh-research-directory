import { AlertTriangle, CheckCircle2, Clock, HelpCircle } from "lucide-react";
import { VERIFICATION_LABELS, formatDateShort } from "@/lib/api";

interface VerificationBadgeProps {
  status?: string | null;
  verifiedAt?: string | null;
  showDate?: boolean;
}

export function VerificationBadge({
  status = "unverified",
  verifiedAt,
  showDate = false,
}: VerificationBadgeProps) {
  const key = status || "unverified";
  const meta = VERIFICATION_LABELS[key] || VERIFICATION_LABELS.unverified;

  const Icon =
    key === "verified"
      ? CheckCircle2
      : key === "partially_verified" || key === "pending_review"
      ? Clock
      : key === "disputed"
      ? AlertTriangle
      : HelpCircle;

  return (
    <span className="inline-flex flex-wrap items-center gap-2" title={meta.description}>
      <span className={meta.cssClass}>
        <Icon className="h-3.5 w-3.5 shrink-0" />
        {meta.label}
      </span>
      {showDate && verifiedAt && (
        <span className="text-xs" style={{ color: "var(--text-muted)" }}>
          Checked {formatDateShort(verifiedAt)}
        </span>
      )}
    </span>
  );
}
