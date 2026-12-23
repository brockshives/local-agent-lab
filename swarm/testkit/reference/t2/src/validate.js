const str = (v) => (typeof v === 'string' ? v : '');

function emailOk(email) {
  if (/\s/.test(email)) return false;
  const parts = email.split('@');
  if (parts.length !== 2) return false;
  const [local, domain] = parts;
  if (!local || !domain) return false;
  const labels = domain.split('.');
  if (labels.length < 2 || labels.some((l) => l.length === 0)) return false;
  return /^[a-z]{2,}$/.test(labels[labels.length - 1]);
}

function normalizePhone(phone) {
  let digits = phone.replace(/[\s\-.()]/g, '');
  if (digits.startsWith('+1')) digits = digits.slice(2);
  else if (digits.length === 11 && digits.startsWith('1')) digits = digits.slice(1);
  if (!/^[2-9]\d{9}$/.test(digits)) return null;
  return `+1${digits}`;
}

export function validateContact(input) {
  const src = input && typeof input === 'object' ? input : {};
  const errors = {};
  const data = {
    name: str(src.name).trim().replace(/\s+/g, ' '),
    email: str(src.email).trim().toLowerCase(),
    phone: str(src.phone).trim(),
    company: str(src.company).trim(),
    message: str(src.message).trim(),
  };

  if (data.name.length < 2 || data.name.length > 80) errors.name = 'Enter your name (2 to 80 characters).';
  if (!emailOk(data.email)) errors.email = 'Enter a valid email address.';

  if (data.phone !== '') {
    const normalized = normalizePhone(data.phone);
    if (normalized) data.phone = normalized;
    else errors.phone = 'Enter a 10-digit US phone number.';
  }

  if (data.company.length > 100) errors.company = 'Company name is too long (100 characters max).';
  if (data.message.length < 10 || data.message.length > 2000) {
    errors.message = 'Enter a message (10 to 2000 characters).';
  }

  return { valid: Object.keys(errors).length === 0, errors, data };
}
