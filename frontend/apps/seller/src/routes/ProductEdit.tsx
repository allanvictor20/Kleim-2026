import { PageHeader, SkeletonList } from "@kleim/ui";
import { useNavigate, useParams } from "react-router-dom";
import { ProductForm } from "../features/products/ProductForm";
import { useProduct } from "../lib/api";

export function ProductEditScreen() {
  const { id } = useParams();
  const navigate = useNavigate();
  const product = useProduct(id);
  if (id && product.isLoading) return <SkeletonList rows={4} />;
  return (
    <>
      <PageHeader
        title={id ? "Edit product" : "New product"}
        back={() => navigate("/products")}
        subtitle={product.data ? `Status: ${product.data.status}` : "Starts as a draft until you publish."}
      />
      <ProductForm
        key={product.data?.id ?? "new"}
        product={product.data}
        onDone={() => navigate("/products")}
      />
    </>
  );
}
