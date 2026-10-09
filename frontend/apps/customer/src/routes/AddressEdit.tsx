import { Button, ConfirmDialog, PageHeader, SkeletonList, useToast } from "@kleim/ui";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AddressForm } from "../features/addresses/AddressForm";
import { useAddresses, useDeleteAddress } from "../features/addresses/api";

export function AddressEditScreen() {
  const { id } = useParams();
  const navigate = useNavigate();
  const addresses = useAddresses();
  const remove = useDeleteAddress();
  const toast = useToast();
  const [confirm, setConfirm] = useState(false);
  const address = id ? addresses.data?.find((a) => a.id === id) : undefined;
  const back = () => navigate(-1);

  if (id && addresses.isLoading) return <SkeletonList rows={3} />;
  return (
    <>
      <PageHeader title={id ? "Edit address" : "New address"} back={back} />
      <AddressForm address={address} onDone={back} />
      {address ? (
        <>
          <Button variant="danger" full onClick={() => setConfirm(true)}>
            Delete address
          </Button>
          <ConfirmDialog
            open={confirm}
            title="Delete this address?"
            message="Orders already placed keep their delivery details."
            confirmLabel="Delete"
            danger
            loading={remove.isPending}
            onClose={() => setConfirm(false)}
            onConfirm={async () => {
              if (address.id) await remove.mutateAsync(address.id);
              toast("Address deleted");
              navigate("/profile", { replace: true });
            }}
          />
        </>
      ) : null}
    </>
  );
}
