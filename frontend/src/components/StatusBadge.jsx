import { CheckCircle2, XCircle, AlertTriangle } from "lucide-react";

const CONFIG = {
  compliant: { label: "Compliant", Icon: CheckCircle2 },
  non_compliant: { label: "Non-Compliant", Icon: XCircle },
  needs_review: { label: "Needs Review", Icon: AlertTriangle },
};

export default function StatusBadge({ status }) {
  const cfg = CONFIG[status] || { label: status, Icon: AlertTriangle };
  const { label, Icon } = cfg;
  return (
    <span className={`badge badge-${status}`}>
      <Icon size={13} strokeWidth={2.5} />
      {label}
    </span>
  );
}
