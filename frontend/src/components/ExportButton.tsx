import { Download } from 'lucide-react';
import { getExportUrl } from '../lib/api';

interface Props {
  jobId: string;
}

export function ExportButton({ jobId }: Props) {
  return (
    <a
      href={getExportUrl(jobId)}
      download
      className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-xs transition-colors border border-zinc-700"
    >
      <Download className="w-4 h-4" />
      Export JSON
    </a>
  );
}
