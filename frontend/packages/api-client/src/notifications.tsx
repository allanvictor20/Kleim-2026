import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatDateTime } from "@kleim/types";
import { BottomSheet, Button, Card, EmptyState, IconButton, PageHeader, SkeletonList } from "@kleim/ui";
import { useState } from "react";
import { useAuthStore } from "./auth-store";
import { api, call, request } from "./client";

export function useUnreadCount() {
  const status = useAuthStore((s) => s.status);
  return useQuery({
    queryKey: ["notifications", "unread"],
    enabled: status === "authenticated",
    queryFn: async () => (await call(api.GET("/notifications"))).unread ?? 0,
    refetchInterval: 30_000,
  });
}

/** Bell with unread badge, used in every app's header. */
export function NotificationBell({ onOpen }: { onOpen: () => void }) {
  const unread = useUnreadCount();
  return <IconButton icon="bell" label="Notifications" badge={unread.data ?? 0} onClick={onOpen} />;
}

/** In-app notification list (NOT-01); tapping an order notification opens it. */
export function NotificationsScreen({ onOpenOrder }: { onOpenOrder?: (orderId: string) => void }) {
  const qc = useQueryClient();
  const list = useInfiniteQuery({
    queryKey: ["notifications", "list"],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => call(api.GET("/notifications", { params: { query: { cursor: pageParam } } })),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  const readAll = useMutation({
    mutationFn: () => request("/notifications/read-all", { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const open = async (id: string, orderId?: string | null) => {
    await request(`/notifications/${id}/read`, { method: "POST" }).catch(() => undefined);
    void qc.invalidateQueries({ queryKey: ["notifications"] });
    if (orderId && onOpenOrder) onOpenOrder(orderId);
  };
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <>
      <PageHeader
        title="Notifications"
        actions={
          items.some((n) => !n.read_at) ? (
            <Button variant="text" onClick={() => readAll.mutate()}>
              Mark all read
            </Button>
          ) : null
        }
      />
      <PushPrompt />
      {list.isLoading ? (
        <SkeletonList rows={4} height={64} />
      ) : items.length === 0 ? (
        <EmptyState title="Nothing new" text="Order updates and messages from Kleim appear here." />
      ) : (
        <div className="k-stack">
          {items.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => void open(n.id, (n.data?.order_id as string | undefined) ?? null)}
              style={{ border: 0, padding: 0, background: "none", textAlign: "left" }}
            >
              <Card urgent={!n.read_at}>
                <div className="k-row k-between">
                  <span className="k-strong">{n.title}</span>
                  <span className="k-caption k-muted">{formatDateTime(n.created_at)}</span>
                </div>
                <span className="k-small k-muted">{n.body}</span>
              </Card>
            </button>
          ))}
          {list.hasNextPage ? (
            <Button variant="outline" full onClick={() => void list.fetchNextPage()}>
              Show older
            </Button>
          ) : null}
        </div>
      )}
    </>
  );
}

/**
 * Push permission prompt with an explanation first (M8). Registers the browser push subscription as the
 * device token when a public key is configured (VITE_PUSH_PUBLIC_KEY); otherwise in-app and SMS still work.
 */
export function PushPrompt() {
  const [open, setOpen] = useState(false);
  const supported = typeof window !== "undefined" && "Notification" in window && "serviceWorker" in navigator;
  const [permission, setPermission] = useState(supported ? Notification.permission : "denied");
  if (!supported || permission !== "default") return null;
  const enable = async () => {
    const result = await Notification.requestPermission();
    setPermission(result);
    setOpen(false);
    if (result !== "granted") return;
    const key = (import.meta as { env?: Record<string, string> }).env?.VITE_PUSH_PUBLIC_KEY;
    if (!key) return;
    try {
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
      await request("/me/push-tokens", {
        method: "POST",
        body: JSON.stringify({ token: JSON.stringify(sub.toJSON()), platform: "web" }),
      });
    } catch {
      /* push stays off; SMS and in-app still reach the user */
    }
  };
  return (
    <>
      <Card>
        <div className="k-row k-between">
          <span className="k-small">Get order updates even when Kleim is closed.</span>
          <Button small variant="outline" onClick={() => setOpen(true)}>
            Turn on
          </Button>
        </div>
      </Card>
      <BottomSheet open={open} onClose={() => setOpen(false)} title="Turn on notifications?">
        <p className="k-muted">
          We’ll only send order updates: confirmations, rider on the way and delivery. You can mute non-urgent
          ones any time.
        </p>
        <Button full onClick={() => void enable()}>
          Allow notifications
        </Button>
        <Button variant="text" full onClick={() => setOpen(false)}>
          Not now
        </Button>
      </BottomSheet>
    </>
  );
}
