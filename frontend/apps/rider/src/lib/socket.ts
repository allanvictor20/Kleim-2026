import { riderSocketUrl } from "@kleim/api-client";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

const LOCATION_EVERY_MS = 12_000; // TRK-01: at least every 15 seconds while online

/**
 * While online: keep the rider WebSocket open (offers in) and send the phone's position
 * every ~12 s (location out). Reconnects with backoff when the network drops (ADR-009, ADR-010).
 */
export function useRiderSocket(online: boolean) {
  const qc = useQueryClient();
  const socket = useRef<WebSocket | null>(null);
  const last = useRef<{ lat: number; lng: number } | null>(null);

  useEffect(() => {
    if (!online) return;
    let closed = false;
    let retry = 1000;
    let reconnectTimer: number | undefined;

    const connect = () => {
      const ws = new WebSocket(riderSocketUrl());
      socket.current = ws;
      ws.onopen = () => {
        retry = 1000;
      };
      ws.onmessage = (msg) => {
        try {
          const data = JSON.parse(msg.data as string) as { type?: string };
          if (data.type === "offer") {
            void qc.invalidateQueries({ queryKey: ["rider-deliveries"] });
            if ("vibrate" in navigator) navigator.vibrate?.([200, 100, 200]);
          }
        } catch {
          /* ignore */
        }
      };
      ws.onclose = () => {
        if (closed) return;
        reconnectTimer = window.setTimeout(connect, retry);
        retry = Math.min(retry * 2, 30_000);
      };
    };
    connect();

    const watch = navigator.geolocation?.watchPosition(
      (pos) => {
        last.current = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      },
      () => undefined,
      { enableHighAccuracy: true, maximumAge: 10_000 },
    );
    const sender = window.setInterval(() => {
      const ws = socket.current;
      if (ws && ws.readyState === WebSocket.OPEN && last.current) {
        ws.send(JSON.stringify({ type: "location", ...last.current }));
      }
    }, LOCATION_EVERY_MS);

    return () => {
      closed = true;
      window.clearTimeout(reconnectTimer);
      window.clearInterval(sender);
      if (watch !== undefined) navigator.geolocation?.clearWatch(watch);
      socket.current?.close();
    };
  }, [online, qc]);
}

export function currentPosition(): Promise<{ lat: number; lng: number } | undefined> {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve(undefined);
    navigator.geolocation.getCurrentPosition(
      (p) => resolve({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => resolve(undefined),
      { enableHighAccuracy: true, timeout: 8000 },
    );
  });
}
