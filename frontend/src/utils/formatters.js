export const FILE_BADGE_COLORS = {
  pdf: { bg: 'rgba(224,90,71,0.16)', text: '#E05A47', border: 'rgba(224,90,71,0.4)' },
  docx: { bg: 'rgba(59,130,246,0.16)', text: '#3B82F6', border: 'rgba(59,130,246,0.4)' },
  pptx: { bg: 'rgba(244,162,97,0.16)', text: '#F4A261', border: 'rgba(244,162,97,0.4)' },
  txt: { bg: 'rgba(148,163,184,0.16)', text: '#94A3B8', border: 'rgba(148,163,184,0.4)' },
  md: { bg: 'rgba(88,182,178,0.16)', text: '#58B6B2', border: 'rgba(88,182,178,0.4)' },
};

export const STATUS_COLORS = {
  Completed: 'text-[#2ECC71] bg-[#2ECC71]/10 border-[#2ECC71]/35',
  Failed: 'text-[#D9534F] bg-[#D9534F]/10 border-[#D9534F]/35',
  Queued: 'text-[#E6A23C] bg-[#E6A23C]/10 border-[#E6A23C]/35',
  Uploaded: 'text-[#A6ADB8] bg-[#A6ADB8]/10 border-[#A6ADB8]/30',
};

export const getStatusBadgeClass = (status) =>
  STATUS_COLORS[status] || 'text-[#58B6B2] bg-[#58B6B2]/10 border-[#58B6B2]/35';

export const formatBytes = (bytes = 0) => {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
};

export const formatDate = (iso) => {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
};

export const CATEGORY_OPTIONS = [
  'Person',
  'Organization',
  'Company',
  'Technology',
  'Research Topic',
  'Scientific Concept',
  'Project',
  'Location',
  'Event',
  'Product',
  'Keyword',
];

export const RELATIONSHIP_OPTIONS = [
  'related_to',
  'uses',
  'depends_on',
  'part_of',
  'developed_by',
  'works_for',
  'collaborates_with',
  'causes',
  'influences',
  'studies',
  'belongs_to',
];

export const stripMarkdown = (text = '') =>
  text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/[#*_`>~]/g, '')
    .replace(/\[(\d+)\]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
