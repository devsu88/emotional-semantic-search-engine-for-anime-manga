// Apply the saved theme, or the system one, before the first paint.
(() => {
  let saved = null;
  try {
    saved = localStorage.getItem('vs-theme');
  } catch {
    // Storage can be unavailable (private mode, blocked cookies): follow the system.
  }
  const dark = saved ? saved === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
})();
