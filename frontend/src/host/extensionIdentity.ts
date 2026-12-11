export function extensionModuleName(entryUrl = import.meta.url) {
  // WEB_DIRECTORY uses the installed directory as its key. Vite emits one main.js.
  const pack = new URL(entryUrl).pathname.match(/\/extensions\/([^/]+)\/main\.js$/)?.[1];
  return pack ? `custom_nodes.${decodeURIComponent(pack)}` : undefined;
}
