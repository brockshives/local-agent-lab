import { calculateQuote } from './quote.js';
import { validateContact } from './validate.js';

const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });

export function formatMonthly(amount) {
  return `${usd.format(amount)}/mo`;
}

function wireQuoteForm(form) {
  const total = document.getElementById('quote-total');
  const error = document.getElementById('quote-error');

  const update = () => {
    const data = new FormData(form);
    try {
      const result = calculateQuote({
        devices: Number(data.get('devices')),
        servers: Number(data.get('servers')),
        plan: data.get('plan'),
        addOns: data.getAll('addOns'),
        months: Number(data.get('months')),
      });
      total.textContent = formatMonthly(result.monthly);
      error.textContent = '';
    } catch (err) {
      total.textContent = '';
      error.textContent = err.message;
    }
  };

  form.addEventListener('input', update);
  form.addEventListener('change', update);
  update();
}

function wireContactForm(form) {
  const status = document.getElementById('contact-status');

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const result = validateContact({
      name: data.get('name'),
      email: data.get('email'),
      phone: data.get('phone'),
      company: data.get('company'),
      message: data.get('message'),
    });

    for (const el of form.querySelectorAll('[data-error-for]')) {
      el.textContent = result.errors[el.dataset.errorFor] ?? '';
    }

    if (result.valid) {
      status.textContent = 'Thank you. We will be in touch within one business day.';
      form.reset();
    } else {
      status.textContent = '';
    }
  });
}

if (typeof document !== 'undefined') {
  const quoteForm = document.getElementById('quote-form');
  const contactForm = document.getElementById('contact-form');
  if (quoteForm) wireQuoteForm(quoteForm);
  if (contactForm) wireContactForm(contactForm);
}
