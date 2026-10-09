import { api, call, logout, useMe } from "@kleim/api-client";
import { Button, PageHeader, Select, SkeletonList, Tag, TextInput, useToast } from "@kleim/ui";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useRiderProfile } from "../lib/api";

export function ProfileScreen() {
  const me = useMe();
  const profile = useRiderProfile();
  const qc = useQueryClient();
  const toast = useToast();
  const [vehicle, setVehicle] = useState("boda");
  const [plate, setPlate] = useState("");
  useEffect(() => {
    if (profile.data) {
      setVehicle(profile.data.vehicle_type ?? "boda");
      setPlate(profile.data.plate_number ?? "");
    }
  }, [profile.data]);
  const save = useMutation({
    mutationFn: () =>
      call(
        api.PATCH("/rider/profile", {
          body: { vehicle_type: vehicle as "boda", plate_number: plate || undefined },
        }),
      ),
    onSuccess: (p) => {
      qc.setQueryData(["rider-profile"], p);
      toast("Saved");
    },
  });
  if (profile.isLoading) return <SkeletonList rows={3} />;
  return (
    <>
      <PageHeader title="Profile" subtitle={me.data?.phone} />
      <div className="k-row">
        <Tag tone={profile.data?.id_verified ? "green" : "amber"}>
          {profile.data?.id_verified ? "ID verified" : "ID check pending"}
        </Tag>
      </div>
      <Select
        label="Vehicle"
        value={vehicle}
        onChange={(e) => setVehicle(e.target.value)}
        options={[
          { value: "boda", label: "Boda (motorcycle)" },
          { value: "bicycle", label: "Bicycle" },
          { value: "car", label: "Car" },
          { value: "foot", label: "On foot" },
        ]}
      />
      <TextInput
        label="Number plate"
        value={plate}
        onChange={(e) => setPlate(e.target.value.toUpperCase())}
      />
      <Button big full loading={save.isPending} onClick={() => save.mutate()}>
        Save
      </Button>
      <Button
        variant="text"
        onClick={async () => {
          await logout();
          qc.clear();
        }}
      >
        Sign out
      </Button>
    </>
  );
}
