/** Component preview page: every shared component in its states (Style Guide §5). */
import type { ReactNode } from "react";
import { useState } from "react";
import { Button, Chip, ChipRow, IconButton, Money, Stat, Tag } from "./components/basic";
import {
  CodeBox,
  ColourSwatches,
  Countdown,
  CountdownRing,
  ProductCard,
  ProductCardSkeleton,
  SizeSelector,
  StatusTimeline,
} from "./components/commerce";
import { BottomSheet, EmptyState, useToast } from "./components/feedback";
import { CodeInput, OptionRow, SearchBox, Stepper, TextInput, Toggle } from "./components/forms";

const A = ({ to, className, children }: { to: string; className?: string; children?: ReactNode }) => (
  <a href={to} className={className} onClick={(e) => e.preventDefault()}>
    {children}
  </a>
);

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="k-card k-stack">
      <h2 className="k-section">{title}</h2>
      {children}
    </section>
  );
}

export function ComponentPreview() {
  const [size, setSize] = useState<string | null>("M");
  const [colour, setColour] = useState<string | null>("black");
  const [pay, setPay] = useState("cod");
  const [stock, setStock] = useState(2);
  const [on, setOn] = useState(true);
  const [code, setCode] = useState("");
  const [q, setQ] = useState("");
  const [sheet, setSheet] = useState(false);
  const toast = useToast();
  const soon = new Date(Date.now() + 5 * 60 * 1000).toISOString();
  const product = {
    id: "p1",
    name: "Kitenge wrap dress",
    price: 145000,
    store: { name: "Bella Boutique" },
    distance_km: 3.4,
    in_stock: true,
    arrives: "today 5:40 pm",
    reasons: ["Your size", "Fits wedding"],
  };

  return (
    <div className="k-stack-lg" style={{ maxWidth: 960 }}>
      <h1 className="k-display">Kleim components</h1>
      <p className="k-muted">Check every state in light and dark theme before a module exits.</p>
      <Block title="Buttons">
        <div className="k-row" style={{ flexWrap: "wrap" }}>
          <Button>Place order</Button>
          <Button variant="dark">Dark</Button>
          <Button variant="success">Accept</Button>
          <Button variant="outline">Out of stock</Button>
          <Button variant="text">Clear filters</Button>
          <Button variant="danger">Suspend</Button>
          <Button loading>Loading</Button>
          <Button disabled>Disabled</Button>
          <IconButton icon="bell" label="Notifications" badge={3} />
          <IconButton icon="heart" label="Save" />
        </div>
      </Block>
      <Block title="Chips and tags">
        <ChipRow label="Occasions">
          <Chip selected>Wedding</Chip>
          <Chip>Kwanjula</Chip>
          <Chip soft selected>
            Size M
          </Chip>
        </ChipRow>
        <div className="k-row" style={{ flexWrap: "wrap" }}>
          <Tag>Neutral</Tag>
          <Tag tone="pink">Your size</Tag>
          <Tag tone="green">Arrives today</Tag>
          <Tag tone="amber">Only 2 left</Tag>
          <Tag tone="blue">Preparing</Tag>
          <Money amount={145000} />
        </div>
      </Block>
      <Block title="Product cards">
        <div className="k-grid2" style={{ maxWidth: 400 }}>
          <ProductCard product={product} href="#" link={A} onToggleSave={() => undefined} />
          <ProductCard product={{ ...product, id: "p2", in_stock: false }} href="#" link={A} />
          <ProductCardSkeleton />
        </div>
      </Block>
      <Block title="Size and colour">
        <SizeSelector
          options={[
            { size: "S", available: true },
            { size: "M", available: true },
            { size: "L", available: false },
            { size: "XL", available: true },
          ]}
          value={size}
          onChange={setSize}
        />
        <ColourSwatches colours={["black", "red", "cream"]} value={colour} onChange={setColour} />
      </Block>
      <Block title="Inputs">
        <SearchBox value={q} onChange={setQ} />
        <TextInput label="Landmark" placeholder="Blue gate opposite the chapati stand" />
        <TextInput label="Contact phone" error="Add a phone number the rider can call." />
        <CodeInput label="Drop-off code" digits={4} value={code} onChange={setCode} />
        <OptionRow
          name="pay"
          checked={pay === "cod"}
          onChange={() => setPay("cod")}
          title="Cash on delivery"
        />
        <OptionRow
          name="pay"
          checked={pay === "mtn"}
          onChange={() => setPay("mtn")}
          title="MTN MoMo"
          subtitle="Approve the prompt on your phone"
        />
        <div className="k-row">
          <Stepper label="Stock for M black" value={stock} onChange={setStock} colourCoded />
          <Toggle label="Online" checked={on} onChange={setOn} />
        </div>
      </Block>
      <Block title="Status">
        <StatusTimeline
          items={[
            { label: "Order placed", at: new Date().toISOString(), state: "done" },
            { label: "Store is packing", at: new Date().toISOString(), state: "now" },
            { label: "Picked up by rider", state: "todo" },
            { label: "Payment not completed", state: "bad" },
          ]}
        />
        <CodeBox label="Drop-off code" code="7305" hint="Give this to the rider" />
        <div className="k-row">
          <Countdown deadline={soon} prefix="Respond in" />
          <CountdownRing deadline={soon} totalSeconds={600} />
        </div>
        <div className="k-stats">
          <Stat label="Sales today" value={<Money amount={430000} />} />
          <Stat label="Orders" value="7" />
        </div>
      </Block>
      <Block title="Sheets, toasts and empty states">
        <div className="k-row">
          <Button variant="outline" onClick={() => setSheet(true)}>
            Open sheet
          </Button>
          <Button variant="outline" onClick={() => toast("Added to your bag")}>
            Show toast
          </Button>
        </div>
        <BottomSheet open={sheet} onClose={() => setSheet(false)} title="Start a new bag?">
          <p className="k-muted">Your bag has items from another store. One order comes from one store.</p>
          <Button full onClick={() => setSheet(false)}>
            Start a new bag
          </Button>
        </BottomSheet>
        <EmptyState
          title="No orders yet"
          text="Orders you place show up here with live tracking."
          action={<Button>Start shopping</Button>}
        />
      </Block>
    </div>
  );
}
