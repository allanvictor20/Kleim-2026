import { useAuthStore } from "@kleim/api-client";
import { BottomSheet, Icon, OptionRow } from "@kleim/ui";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useDeliveryAddress } from "../../lib/delivery";
import { useAddresses } from "./api";

/**
 * "Deliver to Hostel" pill on Home; distance and fees are measured from this address. ``detailed``
 * (checkout) also shows the area and landmark so the customer can check where the rider is going.
 */
export function AddressSelector({ detailed = false }: { detailed?: boolean }) {
  const status = useAuthStore((s) => s.status);
  const addresses = useAddresses(status === "authenticated");
  const { addressId, setAddressId } = useDeliveryAddress();
  const [open, setOpen] = useState(false);
  const current = addresses.data?.find((a) => a.id === addressId);

  if (status !== "authenticated") {
    return (
      <Link
        to="/profile"
        className="k-chip k-row"
        style={{ textDecoration: "none", color: "inherit", gap: 6 }}
      >
        <Icon name="pin" size={18} /> Sign in to set your address
      </Link>
    );
  }
  return (
    <>
      {detailed ? (
        <button
          type="button"
          className="k-card k-row k-between"
          style={{
            gap: 10,
            width: "100%",
            textAlign: "left",
            font: "inherit",
            color: "inherit",
            cursor: "pointer",
          }}
          onClick={() => setOpen(true)}
        >
          <span className="k-row" style={{ gap: 10, alignItems: "flex-start" }}>
            <Icon name="pin" size={20} />
            <span className="k-stack" style={{ gap: 2 }}>
              <b>{current ? current.label : "Choose an address"}</b>
              {current ? (
                <span className="k-small k-muted">
                  {current.area}
                  {current.landmark ? ` · ${current.landmark}` : ""}
                </span>
              ) : null}
            </span>
          </span>
          <span className="k-small" style={{ color: "var(--link)", fontWeight: 600 }}>
            Change
          </span>
        </button>
      ) : (
        <button type="button" className="k-chip k-row" style={{ gap: 6 }} onClick={() => setOpen(true)}>
          <Icon name="pin" size={18} />
          <span>
            Deliver to <b>{current ? current.label : "choose address"}</b>
          </span>
        </button>
      )}
      <BottomSheet open={open} onClose={() => setOpen(false)} title="Where should we deliver?">
        {(addresses.data ?? []).map((a) => (
          <OptionRow
            key={a.id}
            name="address"
            checked={a.id === addressId}
            onChange={() => {
              setAddressId(a.id);
              setOpen(false);
            }}
            title={a.label}
            subtitle={`${a.area}${a.landmark ? ` · ${a.landmark}` : ""}`}
            trailing={a.zone ? null : <span className="k-tag k-amber">Outside zones</span>}
          />
        ))}
        <Link to="/profile/addresses/new" className="k-btn k-outline" onClick={() => setOpen(false)}>
          Add a new address
        </Link>
      </BottomSheet>
    </>
  );
}
