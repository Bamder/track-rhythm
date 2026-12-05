export function createCoverFan({ elements, tracks, isBusy, canSelect, onStart, onSelect }) {
  const covers = elements.covers;
  let active = 0;

  function render(animate = true) {
    const step = 30;
    const count = covers.length;

    covers.forEach((cover, index) => {
      // Circular offset: covers wrap around the active item, so browsing loops.
      let offset = index - active;
      if (offset > count / 2) offset -= count;
      else if (offset < -count / 2) offset += count;

      const oldOffset = Number(cover.dataset.fanOffset);
      const hasOldOffset = Number.isFinite(oldOffset);
      const wrapped = animate && hasOldOffset && Math.abs(offset - oldOffset) > count / 2;
      const visible = Math.abs(offset) <= 3;

      cover.dataset.fanOffset = String(offset);
      cover.style.zIndex = String(20 - Math.abs(offset));
      cover.classList.toggle("is-active", offset === 0);
      cover.setAttribute("aria-pressed", offset === 0 ? "true" : "false");
      cover.removeAttribute("title");
      cover.setAttribute("aria-label", tracks[index]?.title ?? `Cover ${index + 1}`);

      const titleEl = cover.querySelector(".cover-title");
      if (titleEl) titleEl.textContent = tracks[index]?.title ?? `Cover ${index + 1}`;

      if (wrapped) {
        // Start just outside the side it enters from, then slide into place.
        const entryOffset = offset + Math.sign(offset - oldOffset);
        cover.style.transition = "none";
        cover.style.setProperty("--angle", `${entryOffset * step}deg`);
        cover.style.opacity = "0";
        cover.style.pointerEvents = "none";
        void cover.offsetWidth;
        cover.style.transition = "";
        cover.style.setProperty("--angle", `${offset * step}deg`);
        cover.style.opacity = visible ? "1" : "0";
        cover.style.pointerEvents = visible ? "auto" : "none";
        return;
      }

      cover.style.setProperty("--angle", `${offset * step}deg`);
      cover.style.opacity = visible ? "1" : "0";
      cover.style.pointerEvents = visible ? "auto" : "none";
    });
  }

  function select(index) {
    if (isBusy() || index === active) return;
    if (!canSelect()) return;

    active = index;
    render();
    onSelect(index, tracks[index]);
  }

  function rotate(direction) {
    select((active + direction + covers.length) % covers.length);
  }

  function setActive(index) {
    active = index;
    render();
  }

  elements.coverPrev.addEventListener("click", () => rotate(-1));
  elements.coverNext.addEventListener("click", () => rotate(1));

  covers.forEach((cover, index) => {
    cover.addEventListener("click", () => {
      if (isBusy()) return;
      if (index === active) onStart();
      else select(index);
    });
  });

  elements.fan.addEventListener("wheel", (event) => {
    if (isBusy()) return;
    event.preventDefault();
    rotate(event.deltaY > 0 ? 1 : -1);
  }, { passive: false });

  return { render, select, rotate, setActive };
}
