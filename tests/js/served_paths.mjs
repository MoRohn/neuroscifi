// The servers' paths on disk, for node checks that load page modules from the source tree (package W). Pocket and the
// console serve their own files at "/", the shared modules at "/presence/" and the voice files at "/voice/", so a page
// module imports "./presence/agent.mjs" (Pocket's and the console's own files) or "../presence/agent.mjs" (a voice
// file): addresses that hold on the server but not in src/. Import this module first, then load the page modules
// with import(): the mapping below is the servers' (presence/__init__.py assets, pocket/server.py, console/server.py).
import { registerHooks } from 'node:module';
import { pathToFileURL } from 'node:url';

const SRC = new URL('../../src/neuroscifi/', import.meta.url);
const under = (url, dir) => typeof url === 'string' && url.startsWith(new URL(dir, SRC).href);
const file = (dir, name) => ({ url: pathToFileURL(new URL(dir + name, SRC).pathname).href, shortCircuit: true });

registerHooks({
  resolve(specifier, context, next) {
    const parent = context.parentURL;
    if (under(parent, 'pocket/web/') || under(parent, 'console/web/')) {
      if (specifier.startsWith('./presence/')) return file('presence/web/', specifier.slice(11));
      if (specifier.startsWith('./voice/')) return file('voice/web/', specifier.slice(8));
    }
    if (under(parent, 'voice/web/') && specifier.startsWith('../presence/')) return file('presence/web/', specifier.slice(12));
    return next(specifier, context);
  },
});
