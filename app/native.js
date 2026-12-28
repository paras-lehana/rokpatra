// The Android app puts one object into the page, window.RokPatraNative (android/BRIDGE.md). In a browser it is missing.
export const native = () => globalThis.RokPatraNative ?? null;
export const phone = () => { try { return JSON.parse(native().appInfo()); } catch { return {}; } };

// One place that hands events to whoever made the call. Every listen and every speak ends with one "done" or one "fail".
const waiting = new Map();
globalThis.onRokPatraNative = json => {
  const event = JSON.parse(json), tell = waiting.get(event.id);
  if (event.state === 'done' || event.state === 'fail') waiting.delete(event.id);
  tell?.(event);
};
/** Calls native.<name>(...args) and sends its events to `tell`. Gives back a function that stops listening to them. */
export function call(name, args, tell) {
  const id = native()[name](...args);      // called on the object: the bridge does not work otherwise
  waiting.set(id, tell);
  return () => waiting.delete(id);
}
