export function createCountdown({ overlay, number }) {
  let timer = 0;
  let value = 0;
  let done = null;
  let running = false;

  function show(next) {
    number.textContent = String(next);
    number.classList.remove("is-tick");
    void number.offsetWidth;
    number.classList.add("is-tick");
  }

  function stop() {
    if (timer) {
      window.clearInterval(timer);
      timer = 0;
    }
    running = false;
    done = null;
    overlay.hidden = true;
  }

  function start(seconds, onDone) {
    stop();

    running = true;
    value = seconds;
    done = onDone;
    overlay.hidden = false;
    show(value);

    timer = window.setInterval(() => {
      value -= 1;
      if (value > 0) {
        show(value);
        return;
      }

      const callback = done;
      stop();
      callback?.();
    }, 1000);
  }

  return {
    start,
    stop,
    get running() {
      return running;
    },
  };
}
