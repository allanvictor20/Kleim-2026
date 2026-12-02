import { OCCASIONS, formatKm } from "@kleim/types";
import { Card, Carousel, Chip, ChipRow, EmptyState, SearchBox, Section, Tag } from "@kleim/ui";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AddressSelector } from "../features/addresses/AddressSelector";
import { useNearbyStores, useProductSearch } from "../features/catalog/api";
import { ProductGrid } from "../features/catalog/ProductGrid";
import { HomeExtras, HomeHeaderActions } from "../features/home/extras";
import { Spotlight } from "../features/home/Spotlight";
import { QuizPrompt } from "../features/recommendations/QuizPrompt";
import { useRecommendations } from "../features/recommendations/api";

/** Home: address, search, occasion chips, featured pick, arrives-today rail, picks and nearby stores (SDD §20). */
export function HomeScreen() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const today = useProductSearch({ deliver_today: true, sort: "best_match" });
  const picks = useRecommendations();
  const stores = useNearbyStores();
  const todayItems = today.data?.pages.flatMap((p) => p.items) ?? [];
  const pickItems = picks.data?.items ?? [];
  // The five best picks with photos lead the page in a carousel; the grid shows the rest.
  const featured = pickItems.filter((p) => p.image_url).slice(0, 5);
  const featuredIds = new Set(featured.map((p) => p.id));
  const restPicks = pickItems.filter((p) => !featuredIds.has(p.id));

  return (
    <>
      <div className="k-row k-between">
        <AddressSelector />
        <div className="k-only-mobile">
          <HomeHeaderActions />
        </div>
      </div>
      <div className="k-hero">
        <h1 className="k-display">What are you dressing for?</h1>
        <p className="k-muted k-only-desk">
          Outfits from Kampala boutiques, delivered the same day. Try them on at your door.
        </p>
        <SearchBox
          value={q}
          onChange={setQ}
          onSubmit={(v) => navigate(`/search?q=${encodeURIComponent(v)}`)}
        />
        <ChipRow label="Occasions">
          {OCCASIONS.map((o) => (
            <Chip key={o.key} onClick={() => navigate(`/search?occasion=${o.key}`)}>
              {o.label}
            </Chip>
          ))}
        </ChipRow>
      </div>
      <HomeExtras />
      {featured.length > 0 ? (
        <Carousel
          label="Picked for you"
          slides={featured.map((item, i) => (
            <Spotlight key={item.id} item={item} position={i} />
          ))}
        />
      ) : null}
      <QuizPrompt />
      {/* Only confirmed same-day promises appear here; the section hides when there are none. */}
      {today.isLoading || todayItems.length > 0 ? (
        <Section
          title="Arrives today"
          action={
            <Link className="k-btn k-text" to="/search?deliver_today=true">
              See all
            </Link>
          }
        >
          <ProductGrid items={todayItems.slice(0, 10)} loading={today.isLoading} context="home_today" rail />
        </Section>
      ) : null}
      <Section title="Picked for you">
        {!picks.isLoading && pickItems.length === 0 ? (
          <EmptyState
            title="No items near you yet"
            text="Boutiques are joining Kleim every week. Check back soon."
          />
        ) : (
          <ProductGrid items={restPicks} loading={picks.isLoading} context="home_picks" />
        )}
      </Section>
      <Section title="Boutiques near you">
        <div className="k-hscroll">
          {(stores.data?.items ?? []).map((s) => (
            <Link
              key={s.id}
              to={`/s/${s.id}`}
              style={{ color: "inherit", textDecoration: "none", flexShrink: 0 }}
            >
              <Card className="k-stack k-store-card" as="article">
                <span className="k-strong">{s.name}</span>
                <span className="k-row" style={{ gap: 6 }}>
                  <Tag tone={s.is_open ? "green" : "neutral"}>{s.is_open ? "Open" : "Closed"}</Tag>
                  {s.distance_km != null ? (
                    <span className="k-small k-muted">{formatKm(s.distance_km)}</span>
                  ) : null}
                </span>
              </Card>
            </Link>
          ))}
        </div>
      </Section>
    </>
  );
}
