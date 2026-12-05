export function createHud(els) {
  function setLoading(text, isError = false) {
    els.loading.textContent = text;
    els.loading.classList.toggle("is-error", isError);
  }

  function setStartState(state) {
    const loading = state === "loading";
    els.startButton.classList.toggle("is-loading", loading);
    els.startButton.setAttribute("aria-busy", loading ? "true" : "false");
    els.startButton.disabled = state !== "ready";
  }

  function showStart() {
    els.startOverlay.hidden = false;
  }

  function hideStart() {
    els.startOverlay.hidden = true;
  }

  function showPause(auto, message) {
    els.pauseTitle.textContent = auto ? "Auto-paused" : "Paused";
    els.pauseMessage.textContent = message;
    els.pauseOverlay.hidden = false;
  }

  function hidePause() {
    els.pauseOverlay.hidden = true;
  }

  function hideResults() {
    els.resultOverlay.hidden = true;
  }

  function update(snapshot) {
    if (!snapshot) {
      reset();
      return;
    }
    els.score.textContent = String(snapshot.score ?? 0).padStart(6, "0");
    els.combo.textContent = String(snapshot.combo ?? 0);
    els.accuracy.textContent = `${Number(snapshot.accuracy ?? 100).toFixed(1)}%`;
  }

  function reset() {
    els.score.textContent = "000000";
    els.combo.textContent = "0";
    els.accuracy.textContent = "100.0%";
    els.judge.className = "judge-pop";
    els.judge.textContent = "";
  }

  function showJudge(label, tone) {
    els.judge.className = "judge-pop";
    els.judge.classList.add(`judge-${tone}`);
    els.judge.textContent = label;
    void els.judge.offsetWidth;
    els.judge.classList.add("is-pop");
  }

  function showResults(snapshot) {
    els.resultScore.textContent = String(snapshot.score ?? 0).padStart(6, "0");
    els.resultCombo.textContent = String(snapshot.maxCombo ?? 0);
    els.resultAccuracy.textContent = `${Number(snapshot.accuracy ?? 100).toFixed(1)}%`;

    const counts = snapshot.counts ?? {};
    const complete = counts.Complete ?? 0;
    const broken = counts.Broken ?? 0;
    els.resultCounts.textContent =
      `Extremely Perfect ${counts.EP ?? 0} | Perfect ${counts.Perfect ?? 0} | ` +
      `Great ${counts.Great ?? 0} | Miss ${counts.Miss ?? 0} | ` +
      `Hold ${complete}/${complete + broken}`;

    els.resultOverlay.hidden = false;
  }

  function showError(text) {
    showStart();
    setStartState("disabled");
    setLoading(text, true);
  }

  return {
    setLoading,
    setStartState,
    showStart,
    hideStart,
    showPause,
    hidePause,
    hideResults,
    update,
    reset,
    showJudge,
    showResults,
    showError,
  };
}
