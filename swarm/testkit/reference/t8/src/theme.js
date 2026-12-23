export function nextTheme(current) {
  return current === 'dark' ? 'light' : 'dark';
}

function applyTheme(theme, button) {
  document.documentElement.setAttribute('data-theme', theme);
  if (button) button.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
}

function init() {
  const button = document.getElementById('theme-toggle');

  let saved = null;
  try {
    saved = localStorage.getItem('theme');
  } catch {
    saved = null;
  }
  if (saved === 'dark' || saved === 'light') applyTheme(saved, button);

  if (!button) return;
  button.addEventListener('click', () => {
    const theme = nextTheme(document.documentElement.getAttribute('data-theme'));
    applyTheme(theme, button);
    try {
      localStorage.setItem('theme', theme);
    } catch {
      // storage unavailable: the choice just will not persist
    }
  });
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
}
