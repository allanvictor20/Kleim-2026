import { ApiError, api, call } from "@kleim/api-client";
import { PAYMENT_METHOD_LABEL, formatDateTime, formatUGX } from "@kleim/types";
import { Button, DataTable, ErrorState, PageHeader, SkeletonList, useToast } from "@kleim/ui";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

/** Force simulated mobile-money outcomes for demos and tests (M6; non-production only). */
export function DevPaymentsScreen() {
  const qc = useQueryClient();
  const toast = useToast();
  const pending = useQuery({
    queryKey: ["dev-payments"],
    queryFn: () => call(api.GET("/dev/payments")),
    refetchInterval: 5000,
  });
  const simulate = useMutation({
    mutationFn: ({ id, outcome }: { id: string; outcome: "success" | "failure" | "timeout" }) =>
      call(
        api.POST("/dev/payments/{payment_id}/simulate", {
          params: { path: { payment_id: id } },
          body: { outcome },
        }),
      ),
    onSuccess: (p) => toast(`Payment ${p.status}`),
    onError: (e) => toast(e instanceof ApiError ? e.message : "Simulation failed"),
    onSettled: () => void qc.invalidateQueries({ queryKey: ["dev-payments"] }),
  });

  return (
    <>
      <PageHeader title="Dev payments" subtitle="Simulated provider only. Not available in production." />
      {pending.isLoading ? (
        <SkeletonList rows={3} />
      ) : pending.isError ? (
        <ErrorState onRetry={() => void pending.refetch()} />
      ) : (
        <DataTable
          rows={pending.data ?? []}
          rowKey={(p) => p.id}
          empty="No payments are waiting. Accept a mobile-money order to create one."
          columns={[
            { header: "Created", cell: (p) => formatDateTime(p.created_at) },
            { header: "Method", cell: (p) => PAYMENT_METHOD_LABEL[p.method] ?? p.method },
            { header: "Attempt", cell: (p) => p.attempt },
            { header: "Amount", numeric: true, cell: (p) => formatUGX(p.amount) },
            {
              header: "Force outcome",
              cell: (p) => (
                <div className="k-row">
                  <Button
                    small
                    variant="success"
                    onClick={() => simulate.mutate({ id: p.id, outcome: "success" })}
                  >
                    Approve
                  </Button>
                  <Button
                    small
                    variant="outline"
                    onClick={() => simulate.mutate({ id: p.id, outcome: "failure" })}
                  >
                    Decline
                  </Button>
                  <Button
                    small
                    variant="text"
                    onClick={() => simulate.mutate({ id: p.id, outcome: "timeout" })}
                  >
                    Time out
                  </Button>
                </div>
              ),
            },
          ]}
        />
      )}
    </>
  );
}
