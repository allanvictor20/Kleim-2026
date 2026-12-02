import { OCCASIONS } from "@kleim/types";
import { Icon, SearchBox, type IconName } from "@kleim/ui";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useProductSearch } from "../features/catalog/api";
import { ProductGrid } from "../features/catalog/ProductGrid";
import { RIDER_URL, SELLER_URL } from "../lib/links";

const STEPS: { icon: IconName; title: string; text: string }[] = [
  {
    icon: "search",
    title: "Pick your occasion",
    text: "Wedding, kwanjula, campus or an interview. Filter by size and budget and see what is near you.",
  },
  {
    icon: "store",
    title: "The boutique confirms",
    text: "The store checks the item is really on the rail within minutes, so you never pay for something sold out.",
  },
  {
    icon: "truck",
    title: "Try it on at your door",
    text: "A rider brings it the same day and waits while you try it. Keep what fits and pay only for that.",
  },
];

const JOIN: { icon: IconName; title: string; text: string; cta: string; to: string }[] = [
  {
    icon: "bag",
    title: "Shop on Kleim",
    text: "Outfits from boutiques across Kampala, delivered the same day.",
    cta: "Create an account",
    to: "/register",
  },
  {
    icon: "store",
    title: "Sell on Kleim",
    text: "List your stock from your phone and reach customers beyond your street.",
    cta: "Open a store",
    to: "/register?role=seller",
  },
  {
    icon: "truck",
    title: "Ride with Kleim",
    text: "Deliver with your boda, choose your hours and get paid per delivery.",
    cta: "Apply to ride",
    to: "/register?role=rider",
  },
];

/** The front door for everyone: shoppers, sellers and riders all start and register here. */
export function LandingScreen() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const featured = useProductSearch({ sort: "best_match" });
  const items = featured.data?.pages.flatMap((p) => p.items) ?? [];
  const collage = items.filter((p) => p.image_url).slice(0, 3);

  return (
    <div className="k-landing">
      <section className="k-lhero">
        <div className="k-wrap k-lhero-in">
          <div className="k-lhero-copy">
            <span className="k-eyebrow">Kampala’s boutiques, one app</span>
            <h1>Find the outfit. Wear it tonight.</h1>
            <p>
              Shop by occasion, size and budget from boutiques near you. Delivered the same day by boda, and
              you try it on at the door before you pay.
            </p>
            <SearchBox
              value={q}
              onChange={setQ}
              onSubmit={(v) => navigate(`/search?q=${encodeURIComponent(v)}`)}
            />
            <div className="k-row k-lhero-cta">
              <Link className="k-btn k-big k-white" to="/register">
                Create free account
              </Link>
              <Link className="k-btn k-big k-ghost" to="/search">
                Browse the shop
              </Link>
            </div>
            <span className="k-small">
              Already with us? <Link to="/login">Sign in</Link>
            </span>
          </div>
          <div className="k-collage" aria-hidden="true">
            {featured.isLoading
              ? [1, 2, 3].map((n) => <div key={n} className={`k-collage-ph k-collage-${n}`} />)
              : collage.map((p, i) => (
                  <img key={p.id} src={p.image_url ?? ""} alt="" className={`k-collage-${i + 1}`} />
                ))}
          </div>
        </div>
      </section>

      <section className="k-wrap k-lsection">
        <h2 className="k-section">What are you dressing for?</h2>
        <div className="k-bubbles">
          {OCCASIONS.map((o) => (
            <Link key={o.key} to={`/search?occasion=${o.key}`} className="k-bubble">
              {o.label}
            </Link>
          ))}
        </div>
      </section>

      <section className="k-wrap k-lsection">
        <h2 className="k-section">How Kleim works</h2>
        <div className="k-cards3">
          {STEPS.map((s, i) => (
            <article key={s.title} className="k-card k-step">
              <span className="k-step-icon">
                <Icon name={s.icon} />
              </span>
              <span className="k-caption k-muted">Step {i + 1}</span>
              <h3>{s.title}</h3>
              <p className="k-muted">{s.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="k-wrap k-lsection">
        <div className="k-row k-between">
          <h2 className="k-section">Trending in Kampala</h2>
          <Link className="k-btn k-text" to="/search">
            See everything
          </Link>
        </div>
        <ProductGrid items={items.slice(0, 10)} loading={featured.isLoading} context="landing" />
      </section>

      <section className="k-ljoin">
        <div className="k-wrap k-lsection">
          <h2 className="k-section">Let’s do it together</h2>
          <div className="k-cards3">
            {JOIN.map((j) => (
              <article key={j.title} className="k-card k-step">
                <span className="k-step-icon k-pinkish">
                  <Icon name={j.icon} />
                </span>
                <h3>{j.title}</h3>
                <p className="k-muted">{j.text}</p>
                <Link className="k-btn k-outline" to={j.to}>
                  {j.cta}
                </Link>
              </article>
            ))}
          </div>
        </div>
      </section>

      <footer className="k-lfooter">
        <div className="k-wrap k-lfooter-in">
          <div className="k-stack" style={{ gap: 6 }}>
            <b>Kleim</b>
            <span className="k-small">Fashion from Kampala boutiques, delivered today.</span>
          </div>
          <nav className="k-row" aria-label="Footer">
            <Link to="/search">Shop</Link>
            <a href={SELLER_URL}>Seller sign in</a>
            <a href={RIDER_URL}>Rider sign in</a>
            <Link to="/login">Customer sign in</Link>
          </nav>
        </div>
      </footer>
    </div>
  );
}
