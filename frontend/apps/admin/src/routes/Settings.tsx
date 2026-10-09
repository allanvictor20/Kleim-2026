import { ApiError, api, call } from "@kleim/api-client";
import { formatDateTime, formatUGX } from "@kleim/types";
import {
  BottomSheet,
  Button,
  Card,
  ConfirmDialog,
  DataTable,
  EmptyState,
  PageHeader,
  Section,
  Select,
  SkeletonList,
  Stat,
  Tag,
  TextArea,
  TextInput,
  Toggle,
  useToast,
} from "@kleim/ui";
import { ZoneEditor, type LatLng } from "@kleim/ui/map";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

type ConfigItem = {
  key: string;
  value: unknown;
  default: unknown;
  kind: string;
  group: string;
  description: string;
  minimum?: number | null;
  maximum?: number | null;
};

const GROUP_LABEL: Record<string, string> = {
  fees: "Fees",
  commission: "Commission",
  riders: "Riders",
  timers: "Timers",
  payments: "Payments",
  payouts: "Payouts",
  discovery: "Discovery and ranking",
  general: "General",
};

function show(value: unknown, kind: string): string {
  if (kind === "json") return JSON.stringify(value);
  if (kind === "bool") return value ? "On" : "Off";
  return String(value);
}

function parse(text: string, kind: string): unknown {
  if (kind === "int") return Number.parseInt(text, 10);
  if (kind === "float") return Number.parseFloat(text);
  if (kind === "bool") return text === "true";
  if (kind === "json") return JSON.parse(text);
  return text;
}

/** Fees, commission, timers and limits; validated, versioned, audited, new orders only (ADM-04). */
export function ConfigPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const config = useQuery({ queryKey: ["admin-config"], queryFn: () => call(api.GET("/admin/config")) });
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [effective, setEffective] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const items = useMemo(() => (config.data ?? []) as ConfigItem[], [config.data]);
  const groups = useMemo(() => {
    const out: Record<string, ConfigItem[]> = {};
    for (const c of items) (out[c.group] ??= []).push(c);
    return out;
  }, [items]);
  const changed = Object.entries(drafts).filter(([k, v]) => {
    const c = items.find((i) => i.key === k);
    return c && v !== show(c.value, c.kind);
  });

  const save = useMutation({
    mutationFn: () => {
      const changes: Record<string, unknown> = {};
      for (const [k, v] of changed) changes[k] = parse(v, items.find((i) => i.key === k)!.kind);
      return call(
        api.PUT("/admin/config", {
          body: { changes, effective_from: effective ? new Date(effective).toISOString() : undefined },
        }),
      );
    },
    onSuccess: () => {
      toast("Settings saved. They apply to new orders.");
      setDrafts({});
      setConfirming(false);
      setError(null);
      void qc.invalidateQueries({ queryKey: ["admin-config"] });
    },
    onError: (e) => {
      setConfirming(false);
      setError(
        e instanceof ApiError
          ? `${e.message}: ${Object.values(e.details ?? {}).join(", ")}`
          : "Couldn’t save",
      );
    },
  });

  if (config.isLoading) return <SkeletonList rows={8} />;
  return (
    <>
      <PageHeader
        title="Settings"
        subtitle="Changes apply to orders placed after they take effect. Every change is kept in the audit log."
        actions={
          <Button disabled={!changed.length} onClick={() => setConfirming(true)}>
            Save {changed.length ? `${changed.length} change${changed.length > 1 ? "s" : ""}` : ""}
          </Button>
        }
      />
      {error ? <Tag tone="pink">{error}</Tag> : null}
      {Object.entries(groups).map(([group, list]) => (
        <Section key={group} title={GROUP_LABEL[group] ?? group}>
          <Card>
            <div className="k-stack">
              {list.map((c) => {
                const value = drafts[c.key] ?? show(c.value, c.kind);
                const hint = [
                  c.minimum != null ? `min ${c.minimum}` : null,
                  c.maximum != null ? `max ${c.maximum}` : null,
                  `default ${show(c.default, c.kind)}`,
                ]
                  .filter(Boolean)
                  .join(" · ");
                if (c.kind === "bool")
                  return (
                    <Toggle
                      key={c.key}
                      label={c.description}
                      checked={value === "On" || value === "true"}
                      onChange={(v) => setDrafts((d) => ({ ...d, [c.key]: String(v) }))}
                    />
                  );
                if (c.kind === "json")
                  return (
                    <TextArea
                      key={c.key}
                      label={`${c.description} (${hint})`}
                      value={value}
                      onChange={(e) => setDrafts((d) => ({ ...d, [c.key]: e.target.value }))}
                    />
                  );
                return (
                  <TextInput
                    key={c.key}
                    label={`${c.description} (${hint})`}
                    inputMode={c.kind === "int" || c.kind === "float" ? "decimal" : undefined}
                    value={value}
                    onChange={(e) => setDrafts((d) => ({ ...d, [c.key]: e.target.value }))}
                  />
                );
              })}
            </div>
          </Card>
        </Section>
      ))}
      <ConfirmDialog
        open={confirming}
        title="Save settings?"
        message={
          <div className="k-stack">
            <ul>
              {changed.map(([k, v]) => {
                const c = items.find((i) => i.key === k)!;
                return (
                  <li key={k}>
                    {c.description}: {show(c.value, c.kind)} → {v}
                  </li>
                );
              })}
            </ul>
            <TextInput
              label="Takes effect (blank = now)"
              type="datetime-local"
              value={effective}
              onChange={(e) => setEffective(e.target.value)}
            />
          </div>
        }
        confirmLabel="Save"
        loading={save.isPending}
        onConfirm={() => save.mutate()}
        onClose={() => setConfirming(false)}
      />
    </>
  );
}

type Zone = { id: string; name: string; area: LatLng[]; surcharge: number; active: boolean };

/** Delivery zones drawn on the map, with surcharge and pause (ADM-04). */
export function ZonesPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const zones = useQuery({ queryKey: ["admin-zones"], queryFn: () => call(api.GET("/admin/zones")) });
  const [editing, setEditing] = useState<Zone | null>(null);
  const [draft, setDraft] = useState<LatLng[]>([]);
  const [name, setName] = useState("");
  const [surcharge, setSurcharge] = useState("0");
  const save = useMutation({
    mutationFn: (z: { id?: string; name: string; area: LatLng[]; surcharge: number; active: boolean }) => {
      const body = { name: z.name, area: z.area, surcharge: z.surcharge, active: z.active };
      return z.id
        ? call(api.PUT("/admin/zones/{zone_id}", { params: { path: { zone_id: z.id } }, body }))
        : call(api.POST("/admin/zones", { body }));
    },
    onSuccess: () => {
      toast("Zone saved");
      setEditing(null);
      setDraft([]);
      setName("");
      setSurcharge("0");
      void qc.invalidateQueries({ queryKey: ["admin-zones"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t save"),
  });
  const list = (zones.data ?? []) as Zone[];
  const edit = (z: Zone) => {
    setEditing(z);
    setDraft(z.area);
    setName(z.name);
    setSurcharge(String(z.surcharge));
  };
  return (
    <>
      <PageHeader
        title="Delivery zones"
        subtitle="Click the map to add corners. Addresses outside every active zone can’t order."
      />
      <ZoneEditor
        zones={list
          .filter((z) => z.id !== editing?.id)
          .map((z) => ({ name: z.name, ring: z.area, active: z.active }))}
        draft={draft}
        onDraftChange={setDraft}
      />
      <Card>
        <div className="k-stack">
          <strong>{editing ? `Edit ${editing.name}` : "New zone"}</strong>
          <span className="k-muted">{draft.length} corners</span>
          <TextInput label="Name" value={name} onChange={(e) => setName(e.target.value)} />
          <TextInput
            label="Surcharge (UGX)"
            inputMode="numeric"
            value={surcharge}
            onChange={(e) => setSurcharge(e.target.value.replace(/\D/g, ""))}
          />
          <div className="k-row">
            <Button
              disabled={draft.length < 3 || name.trim().length < 2}
              loading={save.isPending}
              onClick={() =>
                save.mutate({
                  id: editing?.id,
                  name: name.trim(),
                  area: draft,
                  surcharge: Number(surcharge) || 0,
                  active: editing?.active ?? true,
                })
              }
            >
              Save zone
            </Button>
            <Button variant="outline" onClick={() => setDraft(draft.slice(0, -1))} disabled={!draft.length}>
              Undo corner
            </Button>
            <Button
              variant="text"
              onClick={() => {
                setEditing(null);
                setDraft([]);
                setName("");
              }}
            >
              Clear
            </Button>
          </div>
        </div>
      </Card>
      <DataTable
        rows={list}
        rowKey={(z) => z.id}
        empty="No zones yet. Draw the first one on the map."
        columns={[
          { header: "Zone", cell: (z) => <strong>{z.name}</strong> },
          { header: "Surcharge", numeric: true, cell: (z) => formatUGX(z.surcharge, false) },
          {
            header: "Status",
            cell: (z) => <Tag tone={z.active ? "green" : "neutral"}>{z.active ? "Active" : "Paused"}</Tag>,
          },
          {
            header: "",
            cell: (z) => (
              <div className="k-row">
                <Button small variant="outline" onClick={() => edit(z)}>
                  Edit
                </Button>
                <Button small variant="text" onClick={() => save.mutate({ ...z, active: !z.active })}>
                  {z.active ? "Pause" : "Resume"}
                </Button>
              </div>
            ),
          },
        ]}
      />
    </>
  );
}

/** Coupons: create and deactivate (PROMO-01). */
export function CouponsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const coupons = useQuery({ queryKey: ["admin-coupons"], queryFn: () => call(api.GET("/admin/coupons")) });
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({
    code: "",
    type: "percent" as "percent" | "fixed",
    value: "",
    min_subtotal: "",
    max_uses: "",
    per_user_limit: "1",
    ends_at: "",
  });
  const num = (s: string) => (s ? Number(s) : undefined);
  const create = useMutation({
    mutationFn: () =>
      call(
        api.POST("/admin/coupons", {
          body: {
            code: form.code.trim().toUpperCase(),
            type: form.type,
            value: form.type === "percent" ? Math.round(Number(form.value) * 100) : Number(form.value),
            min_subtotal: num(form.min_subtotal),
            max_uses: num(form.max_uses),
            per_user_limit: num(form.per_user_limit),
            ends_at: form.ends_at ? new Date(form.ends_at).toISOString() : undefined,
          },
        }),
      ),
    onSuccess: () => {
      toast("Coupon created");
      setCreating(false);
      void qc.invalidateQueries({ queryKey: ["admin-coupons"] });
    },
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t create"),
  });
  const toggle = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      call(
        api.PATCH("/admin/coupons/{coupon_id}", { params: { path: { coupon_id: id } }, body: { active } }),
      ),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["admin-coupons"] }),
  });
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));
  return (
    <>
      <PageHeader
        title="Coupons"
        subtitle="Discounts are paid by the platform unless marked seller-funded."
        actions={<Button onClick={() => setCreating(true)}>New coupon</Button>}
      />
      {coupons.isLoading ? (
        <SkeletonList rows={3} />
      ) : (
        <DataTable
          rows={coupons.data ?? []}
          rowKey={(c) => c.id}
          empty="No coupons yet."
          columns={[
            { header: "Code", cell: (c) => <strong>{c.code}</strong> },
            {
              header: "Discount",
              cell: (c) => (c.type === "percent" ? `${c.value / 100}%` : formatUGX(c.value)),
            },
            { header: "Min spend", cell: (c) => (c.min_subtotal ? formatUGX(c.min_subtotal) : "—") },
            { header: "Ends", cell: (c) => (c.ends_at ? formatDateTime(c.ends_at) : "—") },
            {
              header: "Active",
              cell: (c) => (
                <Toggle
                  label={c.code}
                  checked={c.active}
                  onChange={(v) => toggle.mutate({ id: c.id, active: v })}
                />
              ),
            },
          ]}
        />
      )}
      <BottomSheet open={creating} onClose={() => setCreating(false)} title="New coupon">
        <TextInput label="Code" value={form.code} onChange={set("code")} />
        <Select
          label="Type"
          value={form.type}
          onChange={set("type")}
          options={[
            { value: "percent", label: "Percent off" },
            { value: "fixed", label: "Fixed amount off (UGX)" },
          ]}
        />
        <TextInput
          label={form.type === "percent" ? "Percent" : "Amount (UGX)"}
          inputMode="decimal"
          value={form.value}
          onChange={set("value")}
        />
        <TextInput
          label="Minimum spend (UGX, optional)"
          inputMode="numeric"
          value={form.min_subtotal}
          onChange={set("min_subtotal")}
        />
        <TextInput
          label="Total uses (optional)"
          inputMode="numeric"
          value={form.max_uses}
          onChange={set("max_uses")}
        />
        <TextInput
          label="Uses per customer"
          inputMode="numeric"
          value={form.per_user_limit}
          onChange={set("per_user_limit")}
        />
        <TextInput
          label="Ends (optional)"
          type="datetime-local"
          value={form.ends_at}
          onChange={set("ends_at")}
        />
        <Button
          full
          loading={create.isPending}
          disabled={form.code.length < 3 || !Number(form.value)}
          onClick={() => create.mutate()}
        >
          Create coupon
        </Button>
      </BottomSheet>
    </>
  );
}

/** Audit log with filters (AUD-01). */
export function AuditPage() {
  const [action, setAction] = useState("");
  const [targetType, setTargetType] = useState("");
  const [shown, setShown] = useState<{ before?: unknown; after?: unknown } | null>(null);
  const log = useQuery({
    queryKey: ["admin-audit", action, targetType],
    queryFn: () =>
      call(
        api.GET("/admin/audit", {
          params: { query: { action: action || undefined, target_type: targetType || undefined } },
        }),
      ),
  });
  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle="Every staff and money action, newest first. Entries can’t be changed."
      />
      <div className="k-row" style={{ flexWrap: "wrap" }}>
        <TextInput
          label="Action (e.g. config.update)"
          value={action}
          onChange={(e) => setAction(e.target.value.trim())}
        />
        <Select
          label="Target"
          value={targetType}
          onChange={(e) => setTargetType(e.target.value)}
          placeholder="Everything"
          options={[
            "order",
            "store",
            "product",
            "user",
            "fee_config",
            "zone",
            "coupon",
            "refund",
            "payout",
            "ticket",
            "review",
            "delivery",
          ].map((t) => ({ value: t, label: t.replace("_", " ") }))}
        />
      </div>
      {log.isLoading ? (
        <SkeletonList rows={6} />
      ) : !log.data?.length ? (
        <EmptyState title="Nothing found" text="Try a different action or target." />
      ) : (
        <DataTable
          rows={log.data}
          rowKey={(r) => r.id}
          columns={[
            { header: "When", cell: (r) => formatDateTime(r.created_at) },
            { header: "Who", cell: (r) => (r.actor_user_id ? r.actor_user_id.slice(0, 8) : "system") },
            { header: "Action", cell: (r) => <Tag tone="blue">{r.action}</Tag> },
            { header: "Target", cell: (r) => `${r.target_type} ${r.target_id.slice(0, 8)}` },
            {
              header: "",
              cell: (r) => (
                <Button small variant="text" onClick={() => setShown({ before: r.before, after: r.after })}>
                  Details
                </Button>
              ),
            },
          ]}
        />
      )}
      <BottomSheet open={!!shown} onClose={() => setShown(null)} title="Before and after">
        <div className="k-grid2">
          <Stat
            label="Before"
            value={<pre className="k-small">{JSON.stringify(shown?.before ?? null, null, 2)}</pre>}
          />
          <Stat
            label="After"
            value={<pre className="k-small">{JSON.stringify(shown?.after ?? null, null, 2)}</pre>}
          />
        </div>
      </BottomSheet>
    </>
  );
}
