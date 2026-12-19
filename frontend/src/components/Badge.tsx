import React from 'react';
import {
  FileText,
  FileSpreadsheet,
  FileJson,
  FileType,
  Image as ImageIcon,
  File as FileIcon,
} from 'lucide-react';

export function FileTypeBadge({ fileType }: { fileType: string }) {
  const t = fileType.toLowerCase();
  const map: Record<string, { label: string; cls: string; icon: React.ReactNode }> = {
    pdf: { label: 'PDF', cls: 'badge badge-danger', icon: <FileText size={11} /> },
    text: { label: 'TXT/LOG', cls: 'badge badge-neutral', icon: <FileType size={11} /> },
    csv: { label: 'CSV', cls: 'badge badge-success', icon: <FileSpreadsheet size={11} /> },
    json: { label: 'JSON', cls: 'badge badge-info', icon: <FileJson size={11} /> },
    docx: { label: 'DOCX', cls: 'badge badge-navy', icon: <FileText size={11} /> },
    image: { label: 'IMAGE', cls: 'badge badge-warning', icon: <ImageIcon size={11} /> },
  };
  const cfg = map[t] ?? { label: fileType.toUpperCase(), cls: 'badge badge-neutral', icon: <FileIcon size={11} /> };
  return (
    <span className={cfg.cls}>
      {cfg.icon}
      {cfg.label}
    </span>
  );
}

export function CaseStatusBadge({ status }: { status: string }) {
  if (status === 'OPEN') return <span className="badge badge-info">OPEN</span>;
  if (status === 'UNDER_REVIEW') return <span className="badge badge-warning">UNDER REVIEW</span>;
  return <span className="badge badge-success">CLOSED</span>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  if (severity === 'HIGH') return <span className="badge badge-danger">HIGH RISK</span>;
  if (severity === 'MEDIUM') return <span className="badge badge-warning">MEDIUM</span>;
  return <span className="badge badge-info">LOW</span>;
}
