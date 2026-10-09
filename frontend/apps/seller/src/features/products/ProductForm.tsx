import { ApiError, api, call } from "@kleim/api-client";
import { SIZES, formatUGX } from "@kleim/types";
import {
  Button,
  Card,
  Chip,
  ChipRow,
  IconButton,
  Select,
  Stepper,
  TextArea,
  TextInput,
  useToast,
} from "@kleim/ui";
import { useMemo, useState } from "react";
import {
  uploadImage,
  useCategories,
  useInvalidateCatalog,
  useTags,
  type SellerProduct,
  type VariantInput,
} from "../../lib/api";

interface Photo {
  url: string;
  id?: string;
}

const key = (size: string, colour: string) => `${size}|${colour}`;

/** Photo-first listing: 1–4 photos, category, sizes, colours, price, tags (SDD §19, SEL-02). */
export function ProductForm({ product, onDone }: { product?: SellerProduct; onDone: (id: string) => void }) {
  const tags = useTags();
  const categories = useCategories();
  const invalidate = useInvalidateCatalog();
  const toast = useToast();
  const [photos, setPhotos] = useState<Photo[]>(
    product?.images?.map((i) => ({ url: i.url, id: i.id })) ?? [],
  );
  const [name, setName] = useState(product?.name ?? "");
  const [description, setDescription] = useState(product?.description ?? "");
  const [categoryId, setCategoryId] = useState(product?.category_id ?? "");
  const [price, setPrice] = useState(product ? String(product.base_price) : "");
  const activeVariants = (product?.variants ?? []).filter((v) => v.active);
  const [sizes, setSizes] = useState<string[]>(
    activeVariants.length ? [...new Set(activeVariants.map((v) => v.size))] : ["S", "M", "L"],
  );
  const [colours, setColours] = useState<string[]>(
    activeVariants.length ? [...new Set(activeVariants.map((v) => v.colour))] : [],
  );
  const [stock, setStock] = useState<Record<string, number>>(() =>
    Object.fromEntries(activeVariants.map((v) => [key(v.size, v.colour), v.stock_quantity])),
  );
  const [colourDraft, setColourDraft] = useState("");
  const [sizeDraft, setSizeDraft] = useState("");
  const [occasions, setOccasions] = useState<string[]>(product?.occasion_tags ?? []);
  const [styles, setStyles] = useState<string[]>(product?.style_tags ?? []);
  const [busy, setBusy] = useState<"draft" | "publish" | "photo" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const catOptions = useMemo(
    () =>
      (categories.data ?? []).flatMap((c) => [
        { value: c.id, label: c.name },
        ...(c.children ?? []).map((ch) => ({ value: ch.id, label: `${c.name} › ${ch.name}` })),
      ]),
    [categories.data],
  );

  const toggle = (list: string[], value: string, set: (v: string[]) => void) =>
    set(list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);

  const addPhoto = async (file: File | undefined) => {
    if (!file) return;
    if (photos.length >= 4) {
      setError("A product can have up to 4 photos.");
      return;
    }
    setBusy("photo");
    setError(null);
    try {
      const url = await uploadImage(file);
      if (product) {
        const updated = await call(
          api.POST("/seller/products/{product_id}/images", {
            params: { path: { product_id: product.id } },
            body: { url, alt_text: name || product.name },
          }),
        );
        setPhotos(updated.images?.map((i) => ({ url: i.url, id: i.id })) ?? []);
        invalidate();
      } else {
        setPhotos([...photos, { url }]);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "The photo didn’t upload.");
    } finally {
      setBusy(null);
    }
  };

  const removePhoto = async (photo: Photo) => {
    if (product && photo.id) {
      try {
        const updated = await call(
          api.DELETE("/seller/products/{product_id}/images/{image_id}", {
            params: { path: { product_id: product.id, image_id: photo.id } },
          }),
        );
        setPhotos(updated.images?.map((i) => ({ url: i.url, id: i.id })) ?? []);
        invalidate();
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "Couldn’t remove the photo.");
      }
    } else {
      setPhotos(photos.filter((p) => p !== photo));
    }
  };

  const variants = (): VariantInput[] =>
    sizes.flatMap((s) => colours.map((c) => ({ size: s, colour: c, stock_quantity: stock[key(s, c)] ?? 0 })));

  const save = async (publish: boolean) => {
    const basePrice = Number(price.replace(/[^\d]/g, ""));
    if (name.trim().length < 2) return setError("Add a product name.");
    if (!basePrice || basePrice < 500) return setError("Add a price of at least UGX 500.");
    if (!colours.length || !sizes.length) return setError("Add at least one size and one colour.");
    setBusy(publish ? "publish" : "draft");
    setError(null);
    try {
      let id = product?.id;
      const fields = {
        name: name.trim(),
        description: description.trim() || undefined,
        category_id: categoryId || undefined,
        base_price: basePrice,
        occasion_tags: occasions,
        style_tags: styles,
        variants: variants(),
      };
      if (product) {
        await call(
          api.PATCH("/seller/products/{product_id}", {
            params: { path: { product_id: product.id } },
            body: fields,
          }),
        );
      } else {
        const created = await call(api.POST("/seller/products", { body: { ...fields, status: "draft" } }));
        id = created.id;
        for (const [i, p] of photos.entries()) {
          await call(
            api.POST("/seller/products/{product_id}/images", {
              params: { path: { product_id: created.id } },
              body: { url: p.url, alt_text: name.trim(), sort_order: i },
            }),
          );
        }
      }
      if (publish && id) {
        await call(
          api.PATCH("/seller/products/{product_id}", {
            params: { path: { product_id: id } },
            body: { status: "active" },
          }),
        );
      }
      invalidate();
      toast(publish ? "Product is live" : "Saved as draft");
      if (id) onDone(id);
    } catch (e) {
      if (e instanceof ApiError && e.code === "PRODUCT_NOT_PUBLISHABLE") {
        const missing = (e.details.missing as string[]) ?? [];
        const words: Record<string, string> = {
          image: "a photo",
          variant: "a size in stock",
          occasion_tag: "an occasion",
        };
        setError(`Saved as draft. To publish, add ${missing.map((m) => words[m] ?? m).join(" and ")}.`);
        invalidate();
      } else {
        setError(e instanceof ApiError ? e.message : "Couldn’t save. Try again.");
      }
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="k-stack-lg" style={{ maxWidth: 720 }}>
      <section className="k-stack">
        <span className="k-label">Photos ({photos.length}/4)</span>
        <div className="k-row" style={{ flexWrap: "wrap" }}>
          {photos.map((p) => (
            <div key={p.url} style={{ position: "relative", width: 96 }}>
              <img
                src={p.url}
                alt=""
                style={{ width: 96, height: 120, objectFit: "cover", borderRadius: 10 }}
              />
              <IconButton
                icon="close"
                label="Remove photo"
                style={{ position: "absolute", top: 4, right: 4, width: 32, height: 32 }}
                onClick={() => void removePhoto(p)}
              />
            </div>
          ))}
          {photos.length < 4 ? (
            <label
              className="k-card k-row"
              style={{ width: 96, height: 120, justifyContent: "center", cursor: "pointer" }}
            >
              <span className="k-small k-strong" style={{ textAlign: "center" }}>
                {busy === "photo" ? "Uploading…" : "Add photo"}
              </span>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                className="sr-only"
                onChange={(e) => void addPhoto(e.target.files?.[0])}
              />
            </label>
          ) : null}
        </div>
        <span className="k-small k-muted">Plain background, good light, no watermarks.</span>
      </section>

      <TextInput label="Name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
      <div className="k-row" style={{ alignItems: "flex-start" }}>
        <Select
          label="Category"
          options={catOptions}
          placeholder="Choose a category"
          value={categoryId}
          onChange={(e) => setCategoryId(e.target.value)}
        />
        <TextInput
          label="Price (UGX)"
          inputMode="numeric"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
          hint={Number(price) ? formatUGX(Number(price)) : undefined}
        />
      </div>

      <section className="k-stack">
        <span className="k-label">Sizes</span>
        <ChipRow label="Sizes" wrap>
          {[...new Set([...SIZES, ...sizes])].map((s) => (
            <Chip key={s} selected={sizes.includes(s)} onClick={() => toggle(sizes, s, setSizes)}>
              {s}
            </Chip>
          ))}
        </ChipRow>
        <form
          className="k-row"
          onSubmit={(e) => {
            e.preventDefault();
            const v = sizeDraft.trim().toUpperCase();
            if (v && !sizes.includes(v)) setSizes([...sizes, v]);
            setSizeDraft("");
          }}
        >
          <TextInput
            label="Other size (e.g. 42)"
            value={sizeDraft}
            onChange={(e) => setSizeDraft(e.target.value)}
          />
          <Button type="submit" variant="outline" small>
            Add size
          </Button>
        </form>
      </section>

      <section className="k-stack">
        <span className="k-label">Colours</span>
        <ChipRow label="Colours" wrap>
          {colours.map((c) => (
            <Chip
              key={c}
              selected
              onClick={() => setColours(colours.filter((x) => x !== c))}
              aria-label={`Remove ${c}`}
            >
              {c} ×
            </Chip>
          ))}
        </ChipRow>
        <form
          className="k-row"
          onSubmit={(e) => {
            e.preventDefault();
            const v = colourDraft.trim().toLowerCase();
            if (v && !colours.includes(v)) setColours([...colours, v]);
            setColourDraft("");
          }}
        >
          <TextInput
            label="Add a colour"
            placeholder="red"
            value={colourDraft}
            onChange={(e) => setColourDraft(e.target.value)}
          />
          <Button type="submit" variant="outline" small>
            Add colour
          </Button>
        </form>
      </section>

      {sizes.length && colours.length ? (
        <section className="k-stack">
          <span className="k-label">Stock per size and colour</span>
          {colours.map((c) => (
            <Card key={c}>
              <span className="k-strong" style={{ textTransform: "capitalize" }}>
                {c}
              </span>
              <div className="k-stack" style={{ marginTop: 8 }}>
                {sizes.map((s) => (
                  <div key={s} className="k-row k-between">
                    <span>{s}</span>
                    <Stepper
                      label={`stock for ${s} ${c}`}
                      value={stock[key(s, c)] ?? 0}
                      onChange={(v) => setStock({ ...stock, [key(s, c)]: v })}
                      colourCoded
                    />
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </section>
      ) : null}

      <section className="k-stack">
        <span className="k-label">Occasions (at least one)</span>
        <ChipRow label="Occasions" wrap>
          {(tags.data?.occasions ?? []).map((t) => (
            <Chip
              key={t.key}
              soft
              selected={occasions.includes(t.key)}
              onClick={() => toggle(occasions, t.key, setOccasions)}
            >
              {t.label}
            </Chip>
          ))}
        </ChipRow>
        <span className="k-label">Style</span>
        <ChipRow label="Styles" wrap>
          {(tags.data?.styles ?? []).map((t) => (
            <Chip
              key={t.key}
              soft
              selected={styles.includes(t.key)}
              onClick={() => toggle(styles, t.key, setStyles)}
            >
              {t.label}
            </Chip>
          ))}
        </ChipRow>
      </section>

      <TextArea label="Description" value={description} onChange={(e) => setDescription(e.target.value)} />
      {error ? (
        <p className="k-error-text" role="alert">
          {error}
        </p>
      ) : null}
      <div className="k-row">
        <Button variant="outline" loading={busy === "draft"} onClick={() => void save(false)}>
          Save draft
        </Button>
        <Button loading={busy === "publish"} onClick={() => void save(true)}>
          {product?.status === "active" ? "Save changes" : "Publish"}
        </Button>
      </div>
    </div>
  );
}
