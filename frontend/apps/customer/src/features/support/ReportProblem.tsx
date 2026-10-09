import { ApiError, api, call } from "@kleim/api-client";
import { Button, Card, EmptyState, OptionRow, PageHeader, TextArea, useToast } from "@kleim/ui";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

type TicketType = "wrong_item" | "damaged" | "not_received" | "late" | "rider_issue" | "payment" | "other";

const TYPES: { value: TicketType; label: string; hint: string }[] = [
  { value: "wrong_item", label: "Wrong item", hint: "Different size, colour or product" },
  { value: "damaged", label: "Damaged", hint: "Torn, stained or broken" },
  { value: "not_received", label: "Didn’t arrive", hint: "Marked delivered but not with you" },
  { value: "late", label: "Very late", hint: "Much later than promised" },
  { value: "rider_issue", label: "Rider", hint: "Behaviour or handover problem" },
  { value: "payment", label: "Payment", hint: "Charged wrongly or twice" },
  { value: "other", label: "Something else", hint: "Tell us below" },
];

/** "Report a problem" on an order (CUS-08). Support replies by SMS or call. */
export function ReportProblemScreen() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [type, setType] = useState<TicketType | null>(null);
  const [description, setDescription] = useState("");
  const send = useMutation({
    mutationFn: () =>
      call(
        api.POST("/support/tickets", {
          body: { order_id: id, type: type!, description: description.trim() || undefined },
        }),
      ),
    onError: (e) => toast(e instanceof ApiError ? e.message : "Couldn’t send. Try again."),
  });

  if (send.isSuccess) {
    return (
      <EmptyState
        title="We’re on it"
        text="Our team will call or text you, usually within an hour during opening times."
        action={<Button onClick={() => navigate(`/orders/${id}`)}>Back to order</Button>}
      />
    );
  }
  return (
    <>
      <PageHeader
        title="Report a problem"
        subtitle="Pick what went wrong."
        back={() => navigate(`/orders/${id}`)}
      />
      <Card>
        <div className="k-stack">
          {TYPES.map((t) => (
            <OptionRow
              key={t.value}
              title={t.label}
              subtitle={t.hint}
              name="problem"
              checked={type === t.value}
              onChange={() => setType(t.value)}
            />
          ))}
        </div>
      </Card>
      <TextArea
        label="What happened? (optional)"
        maxLength={1000}
        value={description}
        onChange={(e) => setDescription(e.target.value)}
      />
      <Button full disabled={!type} loading={send.isPending} onClick={() => send.mutate()}>
        Send to support
      </Button>
    </>
  );
}
