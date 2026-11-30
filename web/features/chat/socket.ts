import { PROTOCOL_VERSION, type Command, type ServerMessage } from "./protocol";

const PING_MS = 25_000;
/** No message for this long, pongs included, means the connection is dead. */
const SILENCE_MS = 60_000;
const MAX_RETRY_MS = 15_000;
const SIGNED_OUT_CODE = 4001;

export type ConnectionState = "connecting" | "open" | "lost" | "signed_out";

interface Handlers {
  onMessage: (message: ServerMessage) => void;
  onState: (state: ConnectionState) => void;
}

/** The connection to `/ws`: reconnects by itself until it is closed. */
export class ChatSocket {
  private ws: WebSocket | null = null;
  private closed = false;
  private attempts = 0;
  private lastHeard = 0;
  private retryTimer: ReturnType<typeof setTimeout> | undefined;
  private pingTimer: ReturnType<typeof setInterval> | undefined;

  constructor(private readonly handlers: Handlers) {}

  connect(): void {
    if (this.closed || this.ws) return;
    clearTimeout(this.retryTimer);
    this.handlers.onState(this.attempts ? "lost" : "connecting");
    const scheme = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${scheme}://${window.location.host}/ws`);
    this.ws = ws;
    ws.onopen = () => {
      this.attempts = 0;
      this.lastHeard = Date.now();
      this.pingTimer = setInterval(() => this.heartbeat(), PING_MS);
      this.handlers.onState("open");
    };
    ws.onmessage = (event) => {
      this.lastHeard = Date.now();
      try {
        this.handlers.onMessage(JSON.parse(event.data as string) as ServerMessage);
      } catch {
        // A message that is not JSON is none of ours.
      }
    };
    ws.onclose = (event) => {
      if (this.ws === ws) this.dropped(event.code);
    };
  }

  /** Send now; false when there is no open connection. */
  send(command: Command): boolean {
    if (this.ws?.readyState !== WebSocket.OPEN) return false;
    this.ws.send(JSON.stringify({ ...command, protocol_version: PROTOCOL_VERSION }));
    return true;
  }

  close(): void {
    this.closed = true;
    clearTimeout(this.retryTimer);
    clearInterval(this.pingTimer);
    this.ws?.close();
    this.ws = null;
  }

  private heartbeat(): void {
    if (Date.now() - this.lastHeard > SILENCE_MS) {
      const ws = this.ws;
      this.dropped(0);
      ws?.close();
    } else {
      this.send({ type: "ping" });
    }
  }

  private dropped(code: number): void {
    this.ws = null;
    clearInterval(this.pingTimer);
    if (this.closed) return;
    if (code === SIGNED_OUT_CODE) {
      this.handlers.onState("signed_out");
      return;
    }
    this.handlers.onState("lost");
    this.attempts += 1;
    const delay = Math.min(MAX_RETRY_MS, 500 * 2 ** (this.attempts - 1));
    this.retryTimer = setTimeout(() => this.connect(), delay * (0.75 + Math.random() / 2));
  }
}
