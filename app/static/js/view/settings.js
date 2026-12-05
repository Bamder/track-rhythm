const HINTS = {
  keyboard: "Keyboard: F for the up lane, J for the down lane.",
  gesture: "Gesture: flick a hand down for tap; keep it low for hold.",
};

export function createSettings({ elements, mode, onApply }) {
  let selected = mode;

  function sync() {
    for (const option of elements.modeOptions) {
      const active = option.dataset.mode === selected;
      option.classList.toggle("is-active", active);
      option.setAttribute("aria-checked", active ? "true" : "false");
    }
    elements.settingsHint.textContent = HINTS[selected] ?? "";
    const changed = selected !== mode;
    elements.settingsApply.textContent = changed ? "Apply & reload" : "Apply";
    elements.settingsApply.disabled = !changed;
  }

  function open() {
    selected = mode;
    sync();
    elements.settingsOverlay.hidden = false;
  }

  function close() {
    elements.settingsOverlay.hidden = true;
  }

  function choose(next) {
    if (!HINTS[next]) return;
    selected = next;
    sync();
  }

  function apply() {
    const next = selected;
    close();
    onApply(next);
  }

  elements.settingsOpen?.addEventListener("click", open);
  elements.pauseSettings?.addEventListener("click", open);
  elements.settingsClose?.addEventListener("click", close);
  elements.settingsApply?.addEventListener("click", apply);
  for (const option of elements.modeOptions) {
    option.addEventListener("click", () => choose(option.dataset.mode));
  }

  return {
    open,
    close,
    apply,
    choose,
    get selected() {
      return selected;
    },
  };
}
