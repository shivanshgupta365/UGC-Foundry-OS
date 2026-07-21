export function StatusPill({value}: {value: string}) {
  const tone = ['FAILED', 'BLOCK', 'CANCELLED'].includes(value) ? 'danger' : ['APPROVED', 'COMPLETED', 'PASS', 'ACTIVE'].includes(value) ? 'success' : 'neutral';
  return <span className={`status ${tone}`}>{value.replaceAll('_', ' ')}</span>;
}
