/* Runs before first paint: applies the saved theme and language so the page never flashes. */
(function () {
  'use strict';
  var root = document.documentElement;
  var theme = null;
  var lang = null;
  try {
    theme = localStorage.getItem('ca_theme');
    lang = localStorage.getItem('ca_lang');
  } catch (err) { /* storage blocked */ }
  // ?lang=id and ?theme=dark in the address override the saved choice and are remembered.
  try {
    var q = new URLSearchParams(location.search);
    if (q.get('lang') === 'en' || q.get('lang') === 'id') { lang = q.get('lang'); localStorage.setItem('ca_lang', lang); }
    if (q.get('theme') === 'light' || q.get('theme') === 'dark') { theme = q.get('theme'); localStorage.setItem('ca_theme', theme); }
  } catch (err) { /* ignore */ }
  if (theme !== 'light' && theme !== 'dark') theme = 'light';
  if (lang !== 'en' && lang !== 'id') {
    var nav = (navigator.language || 'en').toLowerCase();
    lang = nav.indexOf('id') === 0 || nav.indexOf('ms') === 0 ? 'id' : 'en';
  }
  root.setAttribute('data-theme', theme);
  root.setAttribute('lang', lang);
})();
