import { PageHeader, SkeletonList, Tag } from "@kleim/ui";
import { useNavigate } from "react-router-dom";
import { StoreForm } from "../features/store/StoreForm";
import { useCurrentStore } from "../lib/api";

const STATUS = {
  pending: ["amber", "Waiting for Kleim approval"],
  active: ["green", "Live"],
  suspended: ["pink", "Paused by Kleim"],
} as const;

export function StoreSettingsScreen() {
  const { store, isLoading } = useCurrentStore();
  const navigate = useNavigate();
  if (isLoading) return <SkeletonList rows={4} />;
  const status = store ? STATUS[store.status as keyof typeof STATUS] : undefined;
  return (
    <>
      <PageHeader
        title={store ? "Store" : "Set up your store"}
        subtitle={
          status ? (
            <Tag tone={status[0]}>{status[1]}</Tag>
          ) : (
            "Four quick steps. You can add products while we review your store."
          )
        }
      />
      <StoreForm key={store?.id ?? "new"} store={store} onDone={() => navigate("/products")} />
    </>
  );
}
