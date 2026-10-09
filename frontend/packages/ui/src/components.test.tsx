import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Button, Chip, IconButton } from "./components/basic";
import { SizeSelector, StatusTimeline, arrivalText } from "./components/commerce";
import { EmptyState } from "./components/feedback";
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
