import { ApiError, api, call, logout, request, useMe } from "@kleim/api-client";
import { SIZES, formatDate, formatUGX, isActiveOrder } from "@kleim/types";
import {
  Button,
  Card,
  Chip,
  ChipRow,
  Icon,
  Section,
  SkeletonList,
  Stat,
  Tag,
  TextInput,
  ThemePicker,
  Toggle,
  normalisePhone,
  useToast,
} from "@kleim/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAddresses } from "../features/addresses/api";
import { useFavorites } from "../features/catalog/api";
import { useMyOrders } from "../features/orders/api";
import { RIDER_URL, SELLER_URL } from "../lib/links";

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("") || "K";

/** Account hub: who you are, how you dress, where we deliver, how you pay and sign in. */
export function ProfileScreen() {
  const me = useMe();
  const addresses = useAddresses();
  const orders = useMyOrders();
  const favorites = useFavorites();
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [size, setSize] = useState<string | null>(null);
  const [details, setDetails] = useState<string | null>(null);
  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);

  useEffect(() => {
    if (me.data) {
      setName(me.data.profile?.display_name ?? "");
      setEmail(me.data.email ?? "");
      setPhone(me.data.phone ?? "");
      setSize(me.data.profile?.usual_size ?? null);
    }
  }, [me.data]);

  const saveDetails = useMutation({
    mutationFn: () => {
      const normalised = normalisePhone(phone);
      if (!normalised) throw new Error("Enter a Ugandan mobile number, for example 0772 123456.");
      return call(
        api.PATCH("/me", {
          body: {
            display_name: name.trim() || undefined,
            email: email.trim() || undefined,
            phone: normalised !== me.data?.phone ? normalised : undefined,
          },
        }),
      );
    },
    onSuccess: () => {
      setDetails(null);
      void qc.invalidateQueries({ queryKey: ["me"] });
      toast("Details saved");
    },
    onError: (e) => setDetails(e instanceof Error ? e.message : "Couldn’t save. Try again."),
  });

  const saveSize = useMutation({
    mutationFn: (s: string) => call(api.PATCH("/me", { body: { usual_size: s } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["me"] }),
  });

  const savePassword = useMutation({
    mutationFn: () =>
      request("/me/password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPw || undefined, new_password: newPw }),
      }),
    onSuccess: () => {
      setCurrentPw("");
      setNewPw("");
      setPwError(null);
      void qc.invalidateQueries({ queryKey: ["me"] });
      toast("Password updated");
    },
    onError: (e) => setPwError(e instanceof ApiError ? e.message : "Couldn’t update the password."),
  });

  const settings = useQuery({
    queryKey: ["notification-settings"],
    queryFn: () => call(api.GET("/me/notification-settings")),
  });
  const saveSettings = useMutation({
    mutationFn: (mute: boolean) => call(api.PUT("/me/notification-settings", { body: { mute_push: mute } })),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["notification-settings"] }),
  });

  if (me.isLoading || !me.data) return <SkeletonList rows={4} />;
  const user = me.data;
  const profile = user.profile;
  const roles = user.roles ?? [];
  const role = (r: string) => roles.find((x) => x.role === r);
  const allOrders = orders.data?.pages.flatMap((p) => p.items) ?? [];
  const active = allOrders.filter((o) => isActiveOrder(o.status)).length;
  const budget = (profile?.size_profile as { budget_max?: number } | null | undefined)?.budget_max;
  const displayName = profile?.display_name || "Your account";

  return (
    <>
      <header className="k-profile-head">
        <span className="k-avatar" aria-hidden="true">
          {initials(profile?.display_name ?? "")}
        </span>
        <div className="k-stack" style={{ gap: 4, minWidth: 0 }}>
          <h1 className="k-display">{displayName}</h1>
          <span className="k-profile-meta">
            <span>
              <Icon name="mail" size={16} /> {user.email ?? "Add an email"}
            </span>
            <span>
              <Icon name="phone" size={16} /> {user.phone}
            </span>
          </span>
          <span className="k-row" style={{ gap: 6, flexWrap: "wrap" }}>
            {user.created_at ? (
              <span className="k-pill">Member since {formatDate(user.created_at)}</span>
            ) : null}
            {role("seller") ? <span className="k-pill">Seller</span> : null}
            {role("rider") ? <span className="k-pill">Rider</span> : null}
          </span>
        </div>
      </header>

      <div className="k-stats k-4">
        <Link to="/orders" className="k-statlink">
          <Stat
            label="Orders"
            value={allOrders.length}
            hint={active ? `${active} in progress` : "See your history"}
          />
        </Link>
        <Link to="/saved" className="k-statlink">
          <Stat label="Saved items" value={favorites.data?.length ?? 0} hint="Your wishlist" />
        </Link>
        <Stat label="Addresses" value={addresses.data?.length ?? 0} hint="Where we deliver" />
        <Stat label="Usual size" value={profile?.usual_size ?? "—"} hint="Pre-selected for you" />
      </div>

      <div className="k-profile-grid">
        <div className="k-stack-lg">
          <Card>
            <Section title="Personal details">
              <TextInput
                label="Full name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={60}
              />
              <TextInput
                label="Email address"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                hint="You sign in with this."
              />
              <TextInput
                label="Phone number"
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                hint="Mobile money prompts and rider calls go to this number."
              />
              {details ? (
                <p className="k-error-text" role="alert">
                  {details}
                </p>
              ) : null}
              <Button loading={saveDetails.isPending} onClick={() => saveDetails.mutate()}>
                Save details
              </Button>
            </Section>
          </Card>

          <Card>
            <Section
              title="Style and fit"
              action={
                <Link className="k-btn k-text" to="/quiz">
                  {profile?.preferred_styles?.length ? "Retake style quiz" : "Take the style quiz"}
                </Link>
              }
            >
              <div className="k-stack" style={{ gap: 8 }}>
                <span className="k-label">Usual size</span>
                <ChipRow label="Usual size" wrap>
                  {SIZES.map((s) => (
                    <Chip
                      key={s}
                      selected={size === s}
                      onClick={() => {
                        setSize(s);
                        saveSize.mutate(s);
                      }}
                    >
                      {s}
                    </Chip>
                  ))}
                </ChipRow>
                <span className="k-small k-muted">
                  We pre-select this size and show items that fit first.
                </span>
              </div>
              <Prefs label="Styles you like" values={profile?.preferred_styles ?? []} />
              <Prefs label="Colours you like" values={profile?.preferred_colours ?? []} />
              {budget ? (
                <span className="k-small">
                  <span className="k-muted">Usual budget: </span>
                  <b>up to {formatUGX(budget)}</b>
                </span>
              ) : null}
            </Section>
          </Card>

          <Card>
            <Section
              title="Delivery addresses"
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
                  <Link key={a.id} to={`/profile/addresses/${a.id}`} className="k-listrow">
                    <span className="k-step-icon">
                      <Icon name="pin" size={18} />
                    </span>
                    <span style={{ flex: 1, minWidth: 0 }}>
                      <span className="k-strong">
                        {a.label} {a.is_default ? <Tag tone="blue">Default</Tag> : null}
                      </span>
                      <span className="k-small k-muted" style={{ display: "block" }}>
                        {a.area}
                        {a.landmark ? ` · ${a.landmark}` : ""}
                      </span>
                    </span>
                    <Icon name="forward" size={18} />
                  </Link>
                ))
              )}
            </Section>
          </Card>
        </div>

        <div className="k-stack-lg">
          <Card>
            <Section title="Payment">
              <div className="k-listrow" style={{ cursor: "default" }}>
                <span className="k-step-icon k-pinkish">
                  <Icon name="wallet" size={18} />
                </span>
                <span style={{ flex: 1 }}>
                  <span className="k-strong">Mobile money · {user.phone}</span>
                  <span className="k-small k-muted" style={{ display: "block" }}>
                    MTN MoMo and Airtel Money prompts are sent to your account number automatically. You can
                    also pay cash on delivery.
                  </span>
                </span>
              </div>
            </Section>
          </Card>

          <Card>
            <Section title="Password">
              {user.has_password ? (
                <TextInput
                  label="Current password"
                  type="password"
                  autoComplete="current-password"
                  value={currentPw}
                  onChange={(e) => setCurrentPw(e.target.value)}
                />
              ) : (
                <p className="k-small k-muted">You don’t have a password yet. Set one to sign in by email.</p>
              )}
              <TextInput
                label="New password"
                type="password"
                autoComplete="new-password"
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                hint="At least 8 characters."
                error={pwError}
              />
              <Button
                variant="outline"
                loading={savePassword.isPending}
                disabled={newPw.length < 8}
                onClick={() => savePassword.mutate()}
              >
                {user.has_password ? "Change password" : "Set password"}
              </Button>
            </Section>
          </Card>

          <Card>
            <Section title="Appearance">
              <ThemePicker />
            </Section>
          </Card>

          <Card>
            <Section title="Notifications">
              <div className="k-row k-between">
                <span>
                  <span className="k-strong">Offers and reminders</span>
                  <span className="k-small k-muted" style={{ display: "block" }}>
                    Order updates and delivery codes are always sent.
                  </span>
                </span>
                <Toggle
                  label="Offers and reminders"
                  checked={!(settings.data?.mute_push ?? false)}
                  onChange={(on) => saveSettings.mutate(!on)}
                />
              </div>
            </Section>
          </Card>

          <Card>
            <Section title="Do more with Kleim">
              <a className="k-listrow" href={role("seller") ? SELLER_URL : "/register?role=seller"}>
                <span className="k-step-icon">
                  <Icon name="store" size={18} />
                </span>
                <span style={{ flex: 1 }}>
                  <span className="k-strong">{role("seller") ? "Open the seller app" : "Sell on Kleim"}</span>
                  <span className="k-small k-muted" style={{ display: "block" }}>
                    {role("seller") ? "Manage your store, stock and payouts." : "List your boutique’s stock."}
                  </span>
                </span>
                <Icon name="forward" size={18} />
              </a>
              <a className="k-listrow" href={role("rider") ? RIDER_URL : "/register?role=rider"}>
                <span className="k-step-icon">
                  <Icon name="truck" size={18} />
                </span>
                <span style={{ flex: 1 }}>
                  <span className="k-strong">{role("rider") ? "Open the rider app" : "Ride with Kleim"}</span>
                  <span className="k-small k-muted" style={{ display: "block" }}>
                    {role("rider") ? "See jobs and earnings." : "Deliver with your boda and earn."}
                  </span>
                </span>
                <Icon name="forward" size={18} />
              </a>
            </Section>
          </Card>

          <Button
            variant="outline"
            icon="logout"
            onClick={async () => {
              await logout();
              qc.clear();
              navigate("/");
            }}
          >
            Sign out
          </Button>
        </div>
      </div>
    </>
  );
}

function Prefs({ label, values }: { label: string; values: string[] }) {
  return (
    <div className="k-stack" style={{ gap: 6 }}>
      <span className="k-label">{label}</span>
      {values.length ? (
        <span className="k-row" style={{ gap: 6, flexWrap: "wrap" }}>
          {values.map((v) => (
            <span key={v} className="k-tag k-blue" style={{ textTransform: "capitalize" }}>
              {v.replace("-", " ")}
            </span>
          ))}
        </span>
      ) : (
        <span className="k-small k-muted">Not set yet. The style quiz takes about 30 seconds.</span>
      )}
    </div>
  );
}
