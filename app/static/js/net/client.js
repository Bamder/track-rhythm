/** Browser transport. All judgment and scoring stay in Python. */
export class GameSocket {
  constructor(url, handlers = {}) {
    this.url = url;
    this.handlers = handlers;
    this.socket = null;
    this.closedByUs = false;
  }

  connect() {
    this.socket = new WebSocket(this.url);

    this.socket.addEventListener("open", () => {
      this.handlers.onOpen?.();
    });

    this.socket.addEventListener("message", (event) => {
      let message;
      try {
        message = JSON.parse(event.data);
      } catch (error) {
        this.handlers.onError?.({ message: "Server returned invalid JSON" });
        return;
      }

      if (message.type === "init") {
        this.handlers.onInit?.(message);
      } else if (message.type === "snapshot") {
        this.handlers.onSnapshot?.(message);
      } else if (message.type === "vision") {
        this.handlers.onVision?.(message);
      } else if (message.type === "error") {
        this.handlers.onError?.(message);
      }
    });

    this.socket.addEventListener("error", () => {
      this.handlers.onError?.({ message: "WebSocket connection failed" });
    });

    this.socket.addEventListener("close", () => {
      if (!this.closedByUs) this.handlers.onClose?.();
    });
  }

  send(message) {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) return false;
    this.socket.send(JSON.stringify(message));
    return true;
  }

  sendBinary(data) {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) return false;
    this.socket.send(data);
    return true;
  }

  close() {
    this.closedByUs = true;
    this.socket?.close();
  }

  get ready() {
    return this.socket?.readyState === WebSocket.OPEN;
  }
}
