// Products, plus the categories, barcode, variant and batch endpoints of the same backend module.
import { http, path, type Money, type Page, type PageParams } from "./client";

export interface Category {
  id: string;
  name: string;
}

export interface Variant {
  id: string;
  product_id: string;
  size: string | null;
  color: string | null;
  sku: string | null;
  barcode: string | null;
  /** null = use the product's price */
  selling_price: Money | null;
  purchase_price: Money | null;
  mrp: Money | null;
  stock: Money;
  is_active: boolean;
}

export interface Product {
  id: string;
  category_id: string | null;
  name: string;
  brand: string | null;
  sku: string | null;
  barcode: string | null;
  unit: string;
  hsn_code: string | null;
  /** GST inclusive */
  selling_price: Money;
  purchase_price: Money;
  mrp: Money | null;
  gst_rate: Money;
  stock: Money;
  min_stock: Money;
  has_variants: boolean;
  track_batches: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  variants: Variant[];
}

/** Needs a size or a color. "" in a nullable text field means "not set". */
export interface VariantCreateInput {
  size?: string | null;
  color?: string | null;
  sku?: string | null;
  barcode?: string | null;
  selling_price?: Money | null;
  purchase_price?: Money | null;
  mrp?: Money | null;
  stock?: Money;
}

export type VariantUpdateInput = Omit<VariantCreateInput, "stock"> & { is_active?: boolean };

export interface ProductCreateInput {
  name: string;
  category_id?: string | null;
  brand?: string | null;
  sku?: string | null;
  barcode?: string | null;
  unit?: string;
  hsn_code?: string | null;
  selling_price?: Money;
  purchase_price?: Money;
  mrp?: Money | null;
  gst_rate?: Money;
  /** Opening stock of a plain, non-batch product only. */
  stock?: Money;
  min_stock?: Money;
  /** null = true when variants are sent */
  has_variants?: boolean | null;
  /** null = true for medical and kirana shops */
  track_batches?: boolean | null;
  variants?: VariantCreateInput[];
}

/** Omitted fields are unchanged. Only the fields typed with null can be cleared. */
export interface ProductUpdateInput {
  name?: string;
  category_id?: string | null;
  brand?: string | null;
  sku?: string | null;
  barcode?: string | null;
  unit?: string;
  hsn_code?: string | null;
  selling_price?: Money;
  purchase_price?: Money;
  mrp?: Money | null;
  gst_rate?: Money;
  min_stock?: Money;
  has_variants?: boolean;
  track_batches?: boolean;
}

export interface ProductListParams extends PageParams {
  search?: string;
  category_id?: string;
  brand?: string;
  low_stock?: boolean;
  /** default true */
  is_active?: boolean;
}

export interface BarcodeResult {
  product: Product;
  /** set when the code belongs to a variant */
  variant: Variant | null;
}

export interface Batch {
  id: string;
  product_id: string;
  variant_id: string | null;
  batch_number: string;
  mfg_date: string | null;
  expiry_date: string | null;
  quantity: Money;
  purchase_price: Money;
  mrp: Money | null;
  created_at: string;
}

export interface BatchCreateInput {
  batch_number: string;
  quantity: Money;
  variant_id?: string | null;
  mfg_date?: string | null;
  expiry_date?: string | null;
  /** null = copy from the variant or product */
  purchase_price?: Money | null;
  mrp?: Money | null;
}

export const productsApi = {
  list: (params?: ProductListParams) => http.get<Page<Product>>("/v1/products", params),
  get: (id: string) => http.get<Product>(path`/v1/products/${id}`),
  create: (input: ProductCreateInput) => http.post<Product>("/v1/products", input),
  update: (id: string, input: ProductUpdateInput) => http.put<Product>(path`/v1/products/${id}`, input),
  patch: (id: string, input: ProductUpdateInput) => http.patch<Product>(path`/v1/products/${id}`, input),
  /** Soft delete: the same as setActive(id, false). */
  delete: (id: string) => http.delete(path`/v1/products/${id}`),
  setActive: (id: string, isActive: boolean) =>
    http.patch<Product>(path`/v1/products/${id}/active`, { is_active: isActive }),
  barcode: (code: string) => http.get<BarcodeResult>(path`/v1/products/barcode/${code}`),

  categories: {
    list: (params?: PageParams & { search?: string }) => http.get<Page<Category>>("/v1/categories", params),
    get: (id: string) => http.get<Category>(path`/v1/categories/${id}`),
    create: (name: string) => http.post<Category>("/v1/categories", { name }),
    update: (id: string, name: string) => http.put<Category>(path`/v1/categories/${id}`, { name }),
    delete: (id: string) => http.delete(path`/v1/categories/${id}`),
  },

  variants: {
    add: (productId: string, input: VariantCreateInput) =>
      http.post<Variant>(path`/v1/products/${productId}/variants`, input),
    update: (productId: string, variantId: string, input: VariantUpdateInput) =>
      http.patch<Variant>(path`/v1/products/${productId}/variants/${variantId}`, input),
  },

  batches: {
    list: (productId: string, params?: PageParams) =>
      http.get<Page<Batch>>(path`/v1/products/${productId}/batches`, params),
    add: (productId: string, input: BatchCreateInput) =>
      http.post<Batch>(path`/v1/products/${productId}/batches`, input),
  },
};
