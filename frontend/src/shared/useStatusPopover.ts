import { onScopeDispose, shallowRef } from 'vue';

/** Hover previews the details; clicking the trigger keeps them open. */
export function useStatusPopover() {
  const open = shallowRef(false);
  let pinned = false;
  let pointerInside = false;
  let keyboardFocus = false;
  let closeTimer: ReturnType<typeof setTimeout> | undefined;
  let focusTimer: ReturnType<typeof setTimeout> | undefined;
  let restoringFocus = false;
  let closedByEscape = false;

  function enter() {
    pointerInside = true;
    clearTimeout(closeTimer);
    open.value = true;
  }
  function scheduleClose() {
    clearTimeout(closeTimer);
    closeTimer = setTimeout(() => {
      if (!pointerInside && !pinned && !keyboardFocus) setOpen(false);
    }, 180);
  }
  function leave() {
    pointerInside = false;
    scheduleClose();
  }
  function focus(event: FocusEvent) {
    if (!restoringFocus && event.currentTarget instanceof HTMLElement && event.currentTarget.matches(':focus-visible')) {
      keyboardFocus = true;
      open.value = true;
    }
  }
  function focusIn() {
    keyboardFocus = true;
    clearTimeout(closeTimer);
  }
  function blur() {
    keyboardFocus = false;
    scheduleClose();
  }
  function click(event: MouseEvent) {
    event.preventDefault();
    pin();
  }
  function pin() {
    clearTimeout(closeTimer);
    pinned = true;
    open.value = true;
  }
  function setOpen(value: boolean) {
    open.value = value;
    if (!value) {
      pinned = false;
      keyboardFocus = false;
      clearTimeout(closeTimer);
      restoringFocus = true;
      clearTimeout(focusTimer);
      focusTimer = setTimeout(() => { restoringFocus = false; }, 100);
    }
  }
  function escape() { closedByEscape = true; }
  function closeAutoFocus(event: Event, panel: string) {
    if (!closedByEscape && !document.activeElement?.closest(panel)) event.preventDefault();
    closedByEscape = false;
  }
  onScopeDispose(() => { clearTimeout(closeTimer); clearTimeout(focusTimer); });
  return { open, enter, leave, focus, focusIn, blur, click, pin, setOpen, escape, closeAutoFocus };
}
