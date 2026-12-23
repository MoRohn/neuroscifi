// The HTTP page never accepts an invitation or handles a pairing credential.
const $ = (id) => document.getElementById(id);
const ua = navigator.userAgent;
const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && (navigator.maxTouchPoints > 1 || /Mobile\//.test(ua)));
const os = ios ? 'ios' : /Android/.test(ua) ? 'android' : /Macintosh/.test(ua) ? 'mac'
  : /Windows/.test(ua) ? 'windows' : 'other';
document.documentElement.dataset.os = os;
// Safari handles an installed profile via navigation, not a forced file download.
if (ios) $('download').removeAttribute('download');
for (const el of document.querySelectorAll('main [data-os]')) el.hidden = el.dataset.os !== os;

let timer, checking = false;
function download(open) {
  $('closed').hidden = open;
  const link = $('download');
  link.setAttribute('aria-disabled', String(!open));
  if (open) link.href = '/neuroscifi-ca.crt';
  else link.removeAttribute('href');
}

async function check() {
  if (checking || document.hidden) return;
  checking = true;
  clearTimeout(timer);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 6000);
  const options = { cache: 'no-store', credentials: 'omit', redirect: 'error', signal: controller.signal };
  let info, ready = false;
  try {
    const response = await fetch('/setup.json', options);
    if (!response.ok) throw Error();
    info = await response.json();
    download(info.open && info.certificate);
    const app = new URL(`https://${location.hostname}:${info.https_port}`);
    const icon = await fetch(new URL('/icon.svg', app), options);
    if (icon.ok && icon.headers.get('Content-Type')?.startsWith('image/svg+xml')) {
      ready = true;
      $('next').querySelector('a').href = new URL('/neurosf/pair', app);
    }
  } catch {
    if (!info) download(false);
  } finally {
    checking = false;
    clearTimeout(timeout);
  }
  $('step-check').dataset.trusted = String(ready);
  $('next').hidden = !ready;
  // A failed status request tells us nothing about the certificate window.
  if (ready || !info) $('closed').hidden = true;
  const help = document.querySelector('.secure-help');
  help.hidden = ready || !info;
  if (!help.hidden) help.querySelector('.secure-port').textContent = 'TCP ' + info.https_port;
  const message = ready ? 'Secure connection ready.' : !info
    ? 'Can’t reach your computer. Check your network and keep Pocket running.'
    : 'Setup is reachable. The secure connection isn’t ready yet. Follow the certificate steps above, then return here.';
  if ($('trust').textContent !== message) $('trust').textContent = message;
  if (!ready && !document.hidden) timer = setTimeout(check, 2500);
}
document.addEventListener('visibilitychange', check);
check();
