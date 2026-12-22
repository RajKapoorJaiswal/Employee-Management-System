export function formatINR(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '₹0';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(value));
}

export function formatDateIST(iso) {
  if (!iso) return '—';
  try {
    const d = new Date(iso);
    return d.toLocaleDateString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    });
  } catch {
    return iso;
  }
}

export function formatDateTimeIST(iso) {
  if (!iso) return '—';
  try {
    const d = new Date(iso);
    return d.toLocaleString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export function getStatusVariant(status) {
  const s = String(status || '').toUpperCase();
  if (['ACTIVE', 'PRESENT', 'APPROVED', 'PAID', 'DONE', 'COMPLETED', 'SELECTED', 'CONFIRMED', 'OPEN'].includes(s)) {
    return 'success';
  }
  if (['PENDING', 'LATE', 'PROBATION', 'IN_PROGRESS', 'CALCULATED', 'ONBOARDING', 'SCHEDULED', 'REVIEW', 'INTERVIEW', 'HALF_DAY'].includes(s)) {
    return 'warning';
  }
  if (['REJECTED', 'ABSENT', 'INACTIVE', 'EXITED', 'OFFBOARDING', 'URGENT', 'HIGH', 'CANCELLED'].includes(s)) {
    return 'danger';
  }
  return 'neutral';
}
