// Before first paint (a classic script; CSP script-src 'self'): pick the download for the computer this browser says it
// runs on, so the right button shows from the start. Mac -> the Mac download (beta), Windows -> "not yet", anything
// else -> Linux. A phone or tablet gets the Linux download and a note to download on the computer instead. get.mjs
// lets the person choose another. Without script every download and both ways of opening it show.
(function () {
  var root = document.documentElement;
  var nav = navigator;
  var platform = ((nav.userAgentData && nav.userAgentData.platform) || '') + ' ' + (nav.platform || '');
  var p = platform.toLowerCase();
  var ua = String(nav.userAgent || '').toLowerCase();
  var phone = /android|iphone|ipad|ios/.test(p + ' ' + ua) || (/mac/.test(p) && nav.maxTouchPoints > 1);
  var os = phone ? 'linux' : /mac/.test(p) ? 'mac' : /win/.test(p) ? 'windows' : 'linux';
  root.className += ' js';
  root.setAttribute('data-os', os);
  root.setAttribute('data-guess', phone ? 'phone' : os);
}());
