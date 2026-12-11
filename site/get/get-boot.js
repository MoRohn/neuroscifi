// Before first paint (a classic script; CSP script-src 'self'): with script, the guided page shows one stage at a time,
// the one its address names, so nothing flashes before get.mjs runs. Without script every stage shows, one after another.
(function () {
  var stages = ['discover', 'personalize', 'prepare', 'install', 'initialize', 'awaken'];
  var at = location.hash.slice(1);
  var root = document.documentElement;
  root.className += ' js';
  root.setAttribute('data-at', stages.indexOf(at) >= 0 ? at : 'discover');
}());
