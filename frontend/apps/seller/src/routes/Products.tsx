import { formatUGX } from "@kleim/types";
import {
  Button,
  Chip,
  ChipRow,
  DataTable,
  EmptyState,
  ErrorState,
  PageHeader,
  SkeletonList,
  Tag,
  useToast,
} from "@kleim/ui";
import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { importCsv, useInvalidateCatalog, useProducts, type SellerProduct } from "../lib/api";

const FILTERS = [
  ["", "All"],
  ["active", "Live"],
  ["draft", "Drafts"],
  ["hidden", "Hidden"],
] as const;

const STATUS_TONE = { active: "green", draft: "neutral", hidden: "amber", removed: "pink" } as const;
const STATUS_WORD = { active: "Live", draft: "Draft", hidden: "Hidden", removed: "Removed" } as const;

export function ProductsScreen() {
  const [status, setStatus] = useState("");
  const products = useProducts(status);
  const navigate = useNavigate();
  const invalidate = useInvalidateCatalog();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [importErrors, setImportErrors] = useState<{ row: number; message: string }[]>([]);

  const onImport = async (file: File | undefined) => {
    if (!file) return;
    setImportErrors([]);
    try {
      const r = await importCsv(file);
      toast(`Imported ${r.products_created} products as drafts`);
      invalidate();
    } catch (e) {
      const rows = (e as { details?: { rows?: { row: number; message: string }[] } }).details?.rows;
      setImportErrors(rows ?? [{ row: 0, message: e instanceof Error ? e.message : "Import failed" }]);
    }
  };

  return (
    <>
      <PageHeader
        title="Products"
        subtitle="Photo-first listings with stock per size and colour."
        actions={
          <>
            <Button variant="outline" small onClick={() => fileRef.current?.click()}>
              Import CSV
            </Button>
            <Button small icon="plus" onClick={() => navigate("/products/new")}>
              New product
            </Button>
          </>
        }
      />
      <input
        ref={fileRef}
        type="file"
        accept=".csv,text/csv"
        className="sr-only"
        onChange={(e) => void onImport(e.target.files?.[0])}
      />
      {importErrors.length ? (
        <div className="k-card k-urgent" role="alert">
          <p className="k-strong">Nothing was imported. Fix these rows and try again:</p>
          <ul>
            {importErrors.map((r) => (
              <li key={r.row} className="k-small">
                Row {r.row}: {r.message}
              </li>
            ))}
          </ul>
          <p className="k-small k-muted">
            Columns: name, category, price, size, colour, quantity, tags (separate tags with |).
          </p>
        </div>
      ) : null}
      <ChipRow label="Filter">
        {FILTERS.map(([value, label]) => (
          <Chip key={value} selected={status === value} onClick={() => setStatus(value)}>
            {label}
          </Chip>
        ))}
      </ChipRow>
      {products.isLoading ? (
        <SkeletonList rows={5} height={56} />
      ) : products.isError ? (
        <ErrorState onRetry={() => void products.refetch()} />
      ) : (products.data?.items ?? []).length === 0 ? (
        <EmptyState
          title="No products yet"
          text="Snap 1–4 photos, choose sizes and price, and you’re live in under a minute."
          action={<Button onClick={() => navigate("/products/new")}>Add your first product</Button>}
        />
      ) : (
        <DataTable<SellerProduct>
          rows={products.data?.items ?? []}
          rowKey={(p) => p.id}
          columns={[
            {
              header: "Product",
              cell: (p) => (
                <Link
                  to={`/products/${p.id}`}
                  className="k-row"
                  style={{ color: "inherit", textDecoration: "none" }}
                >
                  {p.image_url ? (
                    <img
                      src={p.image_url}
                      alt=""
                      width={40}
                      height={50}
                      style={{ objectFit: "cover", borderRadius: 8 }}
                    />
                  ) : null}
                  <span className="k-strong">{p.name}</span>
                </Link>
              ),
            },
            {
              header: "Status",
              cell: (p) => (
                <Tag tone={STATUS_TONE[p.status as keyof typeof STATUS_TONE] ?? "neutral"}>
                  {STATUS_WORD[p.status as keyof typeof STATUS_WORD] ?? p.status}
                </Tag>
              ),
            },
            {
              header: "Stock",
              cell: (p) =>
                !p.in_stock ? (
                  <Tag tone="pink">Sold out</Tag>
                ) : p.low_stock ? (
                  <Tag tone="amber">Low stock</Tag>
                ) : (
                  <Tag tone="green">In stock</Tag>
                ),
            },
            { header: "Price", numeric: true, cell: (p) => formatUGX(p.price) },
          ]}
        />
      )}
    </>
  );
}
