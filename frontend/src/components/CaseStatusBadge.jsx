import { FolderOpen, Send, Search, CheckCircle2, Gavel, XCircle } from "lucide-react";

const CONFIG = {
  open: { label: "Open", Icon: FolderOpen },
  notice_issued: { label: "Notice Issued", Icon: Send },
  under_review: { label: "Under Review", Icon: Search },
  resolved: { label: "Resolved", Icon: CheckCircle2 },
  appealed: { label: "Appealed", Icon: Gavel },
  dismissed: { label: "Dismissed", Icon: XCircle },
};

export default function CaseStatusBadge({ status }) {
  const cfg = CONFIG[status] || { label: status, Icon: FolderOpen };
  const { label, Icon } = cfg;
  return (
    <span className={`badge case-badge-${status}`}>
      <Icon size={13} strokeWidth={2.5} />
      {label}
    </span>
  );
}
