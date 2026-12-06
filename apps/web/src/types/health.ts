export type BackendHealth =
  | { connected: true; version: string }
  | { connected: false };
