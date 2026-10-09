import { api, call, logout, useMe } from "@kleim/api-client";
import { SIZES } from "@kleim/types";
import {
  Button,
  Card,
  Chip,
  ChipRow,
  PageHeader,
  Section,
  SkeletonList,
  TextInput,
  useToast,
} from "@kleim/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAddresses } from "../features/addresses/api";

export function ProfileScreen() {
  const me = useMe();
  const addresses = useAddresses();
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [size, setSize] = useState<string | null>(null);

  useEffect(() => {
    if (me.data) {
      setName(me.data.profile?.display_name ?? "");
      setSize(me.data.profile?.usual_size ?? null);
    }
  }, [me.data]);

  const save = useMutation({
    mutationFn: () =>
      call(api.PATCH("/me", { body: { display_name: name || undefined, usual_size: size ?? undefined } })),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["me"] });
      toast("Profile saved");
    },
  });

  if (me.isLoading || !me.data) return <SkeletonList rows={4} />;
  const roles = me.data.roles ?? [];

  return (
    <>
      <PageHeader title="Profile" subtitle={me.data.phone} />
      <Section title="About you">
        <TextInput label="Your name" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
        <div className="k-stack" style={{ gap: 8 }}>
          <span className="k-label">Usual size</span>
          <ChipRow label="Usual size" wrap>
            {SIZES.map((s) => (
              <Chip key={s} selected={size === s} onClick={() => setSize(s)}>
                {s}
              </Chip>
            ))}
          </ChipRow>
          <span className="k-small k-muted">We pre-select this size and show items that fit first.</span>
        </div>
        <Button full loading={save.isPending} onClick={() => save.mutate()}>
          Save profile
        </Button>
        <Link className="k-btn k-text" to="/quiz">
          Update your style, colours and budget
        </Link>
      </Section>
      <Section
        title="Addresses"
        action={
          <Link className="k-btn k-text" to="/profile/addresses/new">
            Add address
          </Link>
        }
      >
        {addresses.isLoading ? (
          <SkeletonList rows={2} height={56} />
        ) : (addresses.data ?? []).length === 0 ? (
          <p className="k-muted">Save a pin and landmark so riders find you first time.</p>
        ) : (
          (addresses.data ?? []).map((a) => (
            <Link
              key={a.id}
              to={`/profile/addresses/${a.id}`}
              style={{ color: "inherit", textDecoration: "none" }}
            >
              <Card>
                <div className="k-row k-between">
                  <span className="k-strong">
                    {a.label}
                    {a.is_default ? (
                      <span className="k-tag k-blue" style={{ marginLeft: 8 }}>
                        Default
                      </span>
                    ) : null}
                  </span>
                  <span className="k-small k-muted">{a.zone ?? "Outside delivery zones"}</span>
                </div>
                <span className="k-small k-muted">
                  {a.area}
                  {a.landmark ? ` · ${a.landmark}` : ""}
                </span>
              </Card>
            </Link>
          ))
        )}
      </Section>
      <Section title="More">
        <Link className="k-btn k-outline k-full" to="/saved">
          Saved items
        </Link>
        <Link className="k-btn k-outline k-full" to="/quiz">
          Style quiz
        </Link>
        {roles.some((r) => r.role === "seller") ? (
          <p className="k-small k-muted">
            You also have a seller account. Open the Kleim Seller app to manage your store.
          </p>
        ) : null}
        <Button
          variant="text"
          onClick={async () => {
            await logout();
            qc.clear();
            navigate("/");
          }}
        >
          Sign out
        </Button>
      </Section>
    </>
  );
}
