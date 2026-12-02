import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Button, Chip, IconButton } from "./components/basic";
import type { ReactNode } from "react";
import { ProductCard, SizeSelector, StatusTimeline, arrivalText, cardReasons } from "./components/commerce";
import { EmptyState, ToastProvider, useToast } from "./components/feedback";
import { Carousel } from "./components/carousel";
import { CodeInput, Stepper, Toggle } from "./components/forms";
import { normalisePhone } from "./components/auth";

describe("Button", () => {
  it("shows loading and disables clicks", () => {
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        Place order
      </Button>,
    );
    const btn = screen.getByRole("button", { name: "Place order" });
    expect(btn).toBeDisabled();
    expect(btn).toHaveAttribute("aria-busy", "true");
    fireEvent.click(btn);
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe("IconButton", () => {
  it("always has an aria-label and badge", () => {
    render(<IconButton icon="bell" label="Notifications" badge={3} />);
    expect(screen.getByRole("button", { name: "Notifications" })).toHaveTextContent("3");
  });
});

describe("Chip", () => {
  it("exposes selection with aria-pressed", () => {
    render(<Chip selected>Wedding</Chip>);
    expect(screen.getByRole("button", { name: "Wedding" })).toHaveAttribute("aria-pressed", "true");
  });
});

describe("SizeSelector", () => {
  it("keeps sold-out sizes visible but disabled", () => {
    const onChange = vi.fn();
    render(
      <SizeSelector
        options={[
          { size: "M", available: true },
          { size: "L", available: false },
        ]}
        value="M"
        onChange={onChange}
      />,
    );
    expect(screen.getByRole("button", { name: "Size L, sold out" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Size M" }));
    expect(onChange).toHaveBeenCalledWith("M");
  });
});

describe("Stepper", () => {
  it("stops at the minimum", () => {
    const onChange = vi.fn();
    render(<Stepper label="stock" value={0} onChange={onChange} />);
    expect(screen.getByRole("button", { name: "Decrease stock" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Increase stock" }));
    expect(onChange).toHaveBeenCalledWith(1);
  });
});

describe("Toggle", () => {
  it("is a switch", () => {
    const onChange = vi.fn();
    render(<Toggle label="Online" checked={false} onChange={onChange} />);
    fireEvent.click(screen.getByRole("switch", { name: "Online" }));
    expect(onChange).toHaveBeenCalledWith(true);
  });
});

describe("CodeInput", () => {
  it("keeps digits only", () => {
    const onChange = vi.fn();
    render(<CodeInput label="Code" digits={4} value="" onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Code"), { target: { value: "12a3" } });
    expect(onChange).toHaveBeenCalledWith("123");
  });
});

describe("StatusTimeline", () => {
  it("renders each step", () => {
    render(
      <StatusTimeline
        items={[
          { label: "Order placed", state: "done" },
          { label: "On the way", state: "now" },
        ]}
      />,
    );
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });
});

describe("EmptyState", () => {
  it("has heading, sentence and action", () => {
    render(<EmptyState title="No orders yet" text="Orders show here." action={<button>Shop</button>} />);
    expect(screen.getByRole("heading", { name: "No orders yet" })).toBeInTheDocument();
  });
});

describe("normalisePhone", () => {
  it("accepts local and international formats", () => {
    expect(normalisePhone("0772 123456")).toBe("+256772123456");
    expect(normalisePhone("+256 772 123 456")).toBe("+256772123456");
    expect(normalisePhone("12345")).toBeNull();
  });
});

describe("arrivalText", () => {
  it("words the deliver-today labels", () => {
    expect(arrivalText("today 5:40 pm")).toBe("Arrives today by 5:40 pm");
    expect(arrivalText("later today 9:50 am")).toBe("Arrives later today");
    expect(arrivalText("tomorrow")).toBe("Arrives tomorrow");
  });
});

describe("cardReasons", () => {
  it("drops the distance reason, which the store line already shows", () => {
    expect(cardReasons(["2.4 km away", "Your size", "Elegant style"])).toEqual([
      "Your size",
      "Elegant style",
    ]);
    expect(cardReasons(undefined)).toEqual([]);
  });
});

const TestLink = ({ to, className, children }: { to: string; className?: string; children?: ReactNode }) => (
  <a href={to} className={className}>
    {children}
  </a>
);

describe("ProductCard", () => {
  afterEach(cleanup);
  const base = { id: "p1", name: "Kitenge wrap dress", price: 145000, store: { name: "Bella Boutique" } };

  it("shows a confirmed same-day badge and one reason", () => {
    render(
      <ProductCard
        product={{
          ...base,
          arrives: "today 5:40 pm",
          distance_km: 3,
          reasons: ["3.0 km away", "Your size", "Elegant style"],
        }}
        href="/p/p1"
        link={TestLink}
      />,
    );
    expect(screen.getByText("Arrives today by 5:40 pm")).toBeTruthy();
    expect(screen.getByText("Your size")).toBeTruthy();
    expect(screen.queryByText("Elegant style")).toBeNull();
    expect(screen.queryByText("3.0 km away")).toBeNull();
  });

  it("hides the badge when the time is not confirmed", () => {
    render(
      <ProductCard product={{ ...base, arrives: "later today 7:45 pm" }} href="/p/p1" link={TestLink} />,
    );
    expect(screen.queryByText(/Arrives/)).toBeNull();
  });
});

describe("Toast", () => {
  afterEach(cleanup);
  function Trigger({ onView }: { onView: () => void }) {
    const toast = useToast();
    return (
      <button
        type="button"
        onClick={() => toast("Added to your bag", { action: { label: "View bag", onClick: onView } })}
      >
        add
      </button>
    );
  }

  it("runs its action and closes", () => {
    const onView = vi.fn();
    render(
      <ToastProvider>
        <Trigger onView={onView} />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByText("add"));
    fireEvent.click(screen.getByText("View bag"));
    expect(onView).toHaveBeenCalledOnce();
    expect(screen.queryByText("Added to your bag")).toBeNull();
  });
});

describe("Carousel", () => {
  afterEach(cleanup);

  it("labels each slide and offers a dot per slide", () => {
    render(
      <Carousel
        label="Picked for you"
        interval={0}
        slides={[<p key="a">A</p>, <p key="b">B</p>, <p key="c">C</p>]}
      />,
    );
    expect(screen.getByRole("region", { name: "Picked for you" })).toBeTruthy();
    expect(screen.getByRole("group", { name: "2 of 3" })).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /Show slide/ })).toHaveLength(3);
    expect(screen.getByRole("button", { name: "Show slide 1" }).getAttribute("aria-current")).toBe("true");
  });

  it("hides the controls for a single slide", () => {
    render(<Carousel label="One" slides={[<p key="a">A</p>]} />);
    expect(screen.queryByRole("button", { name: "Next slide" })).toBeNull();
  });
});
